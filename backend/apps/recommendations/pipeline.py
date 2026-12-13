"""LLM-assisted recommendation pipeline.

 1. load inventory, restrictions, history            (engine.load_user_context)
 2. parse request: rules ∪ LLM structured parse       (query_parser + LLM "parse")
 3. retrieve candidates from PostgreSQL              (engine.recipe_queryset_for)
 4. deterministic dietary/allergen eligibility        (catalog.dietary — hard filter)
 5. availability + explainable score                  (availability, scoring)
 6. LLM ranks / explains / optionally generates       (LLM "rank", JSON schema)
 7. validate output: unknown ids, unsupported claims, ingredient resolution, consistency
 8. re-check dietary rules for generated recipes
 9. blend scores and return ranked results with explanations
If the LLM is unavailable at any point the deterministic result is returned with an explicit status.
"""
from __future__ import annotations

import logging
import re
import time
from decimal import Decimal

from django.conf import settings

from apps.catalog.dietary import IngredientFacts, evaluate, facts_for_ingredient
from apps.catalog.units import Unit

from .availability import RequiredIngredient
from .engine import (
    Candidate,
    Evaluation,
    UserContext,
    effective_profile,
    evaluate_candidate,
    candidate_from_recipe,
    facts_for_ids,
    load_user_context,
    recipe_queryset_for,
    serialize_evaluation,
)
from .llm.base import LLMError, LLMNotConfigured
from .llm.client import LLMClient
from .llm.factory import get_provider
from .llm.prompts import PARSE_SYSTEM, RANK_SYSTEM
from .llm.schemas import GeneratedRecipe, ParsedRequest, RankingResponse
from .models import RecommendationRequest
from .query_parser import QUERY_RESTRICTION_LABELS, ParsedQuery, merge_constraints, parse_query

logger = logging.getLogger("apps.recommendations")

UNSUPPORTED_CLAIM_RE = re.compile(
    r"[^.!?]*\b(безпечн\w*|гіпоалерген\w*|без\s+алерген\w*|не\s+містить\s+алерген\w*|підходить\s+алергік\w*|для\s+алергік\w*)[^.!?]*[.!?]?",
    re.IGNORECASE,
)
STATUS_MESSAGES = {
    "ok": None,
    "disabled": "Використано лише базовий алгоритм (ШІ вимкнено для цього запиту).",
    "demo": "Демо-режим: замість реальної моделі ШІ використано офлайн-заглушку. Порядок сформовано алгоритмом.",
}
RANKING_LABELS = {
    "ml": "Упорядковано власною ML-моделлю SmartRecipe, перевірено алгоритмом безпеки",
    "llm": "Упорядковано за допомогою ШІ, перевірено алгоритмом безпеки",
    "demo": "Демо-режим ШІ (офлайн-заглушка) — порядок сформовано алгоритмом",
    "algorithm": "Упорядковано базовим алгоритмом SmartRecipe",
}


def strip_unsupported_claims(text: str | None) -> tuple[str | None, bool]:
    if not text:
        return text, False
    cleaned, n = UNSUPPORTED_CLAIM_RE.subn("", text)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return (cleaned or None), n > 0


class RecommendationService:
    def __init__(self, user, provider_factory=get_provider):
        self.user = user
        self.provider_factory = provider_factory
        self.llm_status = "disabled"
        self.llm_message: str | None = None
        self.llm_cached = False
        self.provider_name = ""
        self.model_name = ""
        self.provider_kind = "llm"  # llm | ml | demo
        self.rank_blend: float | None = None
        self.needs_features = False
        self._taste = None
        self._core_ids: frozenset[int] = frozenset()
        self._client: LLMClient | None = None

    # ------------------------------------------------------------------ LLM helpers
    def _llm(self) -> LLMClient | None:
        if self._client is not None:
            return self._client
        if self.llm_status not in ("disabled", "pending"):
            return None
        try:
            provider = self.provider_factory()
        except LLMNotConfigured as exc:
            self._fail(exc)
            return None
        self.provider_name, self.model_name = provider.name, provider.model
        self.provider_kind = getattr(provider, "kind", "demo" if provider.is_demo else "llm")
        self.rank_blend = getattr(provider, "rank_blend", None)
        self.needs_features = bool(getattr(provider, "needs_features", False))
        self._client = LLMClient(provider)
        self.llm_status = "demo" if provider.is_demo else "ok"
        return self._client

    def _fail(self, exc: LLMError):
        logger.warning("LLM unavailable: %s", exc.status)
        self.llm_status = exc.status
        self.llm_message = exc.user_message
        self._client = None

    def _llm_parse(self, query: str, ctx: UserContext) -> ParsedQuery | None:
        client = self._llm()
        if not client:
            return None
        try:
            parsed, meta = client.structured("parse", PARSE_SYSTEM, {"query": query}, ParsedRequest)
        except LLMError as exc:
            self._fail(exc)
            return None
        self.llm_cached = self.llm_cached or meta.cached
        out = ParsedQuery(source=self.provider_kind, max_time=parsed.max_total_time_minutes, servings=parsed.servings,
                          categories=parsed.meal_categories, restriction_codes=parsed.dietary_exclusions,
                          preferences=[p.lower()[:20] for p in parsed.preferences])
        for name in parsed.mentioned_ingredients:
            ing_id = ctx.index.resolve(name)
            if ing_id:
                out.include_ingredient_ids.append(ing_id)
            else:
                out.unresolved_ingredients.append(name)
        for name in parsed.excluded_ingredients:
            ing_id = ctx.index.resolve(name)
            if ing_id:
                out.exclude_ingredient_ids.append(ing_id)
        return out

    # ------------------------------------------------------------------ main entry
    def recommend(self, query: str = "", *, max_time: int | None = None, category: str | None = None,
                  mode: str = "auto", allow_generation: bool = True, servings: int | None = None,
                  persist: bool = True) -> dict:
        started = time.monotonic()
        query = (query or "").strip()
        if mode == "deterministic":
            self.llm_status = "disabled"
        else:
            self.llm_status = "pending"
        ctx = load_user_context(self.user)

        rules = parse_query(query, ctx.index)
        llm_parsed = self._llm_parse(query, ctx) if (query and mode != "deterministic") else None
        parsed = merge_constraints(rules, llm_parsed)
        if llm_parsed is not None:
            parsed.source = f"rules+{llm_parsed.source}"
        if max_time:
            parsed.max_time = max_time  # explicit UI filter wins
        if category:
            parsed.categories = [category]
        servings = servings or parsed.servings
        profile = effective_profile(ctx, parsed)

        # --- candidates + hard constraints
        evaluations: list[Evaluation] = []
        excluded: list[dict] = []
        qs = recipe_queryset_for(self.user)
        if category:
            qs = qs.filter(category=category)
        for recipe in qs:
            cand = candidate_from_recipe(recipe)
            if parsed.max_time and cand.total_time > parsed.max_time * 2:
                continue
            ev = evaluate_candidate(cand, ctx, parsed, profile, servings)
            if ev.verdict.blocks_recommendation:
                excluded.append({"name": cand.name, "reason": (ev.verdict.violations or ev.verdict.uncertainties)[0].message})
                continue
            evaluations.append(ev)

        # Explicit intent first: when the request names ingredients and at least one eligible recipe
        # contains any of them, recipes that contain none of them are not shown at all.
        unrelated_hidden = 0
        if parsed.include_ingredient_ids and any(ev.matches_request for ev in evaluations):
            related = [ev for ev in evaluations if ev.matches_request]
            unrelated_hidden = len(evaluations) - len(related)
            evaluations = related
        evaluations.sort(key=lambda e: (e.score.total, -e.candidate.total_time), reverse=True)
        candidates = evaluations[: settings.RECOMMENDATION_MAX_CANDIDATES]

        # --- LLM ranking / generation
        ranking: RankingResponse | None = None
        if mode != "deterministic" and self.llm_status in ("pending", "ok", "demo"):
            ranking = self._llm_rank(query, parsed, ctx, candidates, allow_generation, profile)
        if self.llm_status == "pending":
            self.llm_status = "disabled"

        results, warnings = self._build_results(candidates, ranking, ctx, parsed, profile, servings, excluded)
        summary, summary_flag = strip_unsupported_claims(ranking.summary if ranking else None)
        if summary_flag:
            warnings.append("Видалено неперевірене твердження ШІ щодо безпеки.")

        ranking_source = self._ranking_source(ranking)
        names = ctx.index.names
        response = {
            "query": query,
            "mode": mode,
            "ranking": {"source": ranking_source, "label": RANKING_LABELS[ranking_source]},
            "pantry": {
                "is_empty": ctx.pantry_empty,
                "item_count": len(ctx.pantry),
                "declared_available": [names.get(i, "") for i in parsed.declared_available_ids],
                "message": ("Кухня порожня, тому ми не знаємо, які продукти у вас є. Додайте продукти у «Моя кухня», "
                            "щоб бачити, що доведеться докупити.") if ctx.pantry_empty and not parsed.declared_available_ids else None,
            },
            "relevance": {
                "requested_ingredients": [names.get(i, "") for i in parsed.include_ingredient_ids],
                "unrelated_hidden": unrelated_hidden,
                "no_direct_match": bool(parsed.include_ingredient_ids) and not any(r.get("matches_request") for r in results),
            },
            "llm": {
                "status": self.llm_status,
                "provider": self.provider_name or None,
                "model": self.model_name or None,
                "cached": self.llm_cached,
                "message": self.llm_message or STATUS_MESSAGES.get(self.llm_status),
            },
            "constraints": self._describe_constraints(parsed, ctx, profile),
            "results": results,
            "excluded": {"count": len(excluded), "examples": excluded[:5]},
            "summary": summary,
            "warnings": list(dict.fromkeys(warnings)),
        }
        duration = int((time.monotonic() - started) * 1000)
        if persist:
            req = RecommendationRequest.objects.create(
                user=self.user, query_text=query,
                filters={"max_time": max_time, "category": category, "allow_generation": allow_generation, "servings": servings},
                parsed_constraints=parsed.as_dict(), mode=mode, llm_provider=self.provider_name, llm_model=self.model_name,
                llm_status=self.llm_status, response=response, result_count=len(results), duration_ms=duration,
            )
            response["request_id"] = req.id
        response["duration_ms"] = duration
        return response

    # ------------------------------------------------------------------ ranking
    def _llm_rank(self, query, parsed: ParsedQuery, ctx: UserContext, candidates: list[Evaluation],
                  allow_generation: bool, profile) -> RankingResponse | None:
        client = self._llm()
        if not client:
            return None
        names = ctx.index.names
        forbidden = sorted({names.get(i, "") for i in profile.excluded_ingredients} - {""})
        forbidden += [r.name for r in profile.rules]
        payload = {
            "request": query or "Що приготувати зараз?",
            "constraints": {
                "max_total_time_minutes": parsed.max_time,
                "categories": parsed.categories,
                "preferences": parsed.preferences,
                "servings": parsed.servings,
            },
            # Only the pantry and explicit "у мене є…" claims; ingredients merely mentioned are wishes.
            "available_ingredients": sorted({names.get(i, "") for i in [*ctx.pantry, *parsed.declared_available_ids] if names.get(i)}),
            "pantry_is_empty": ctx.pantry_empty and not parsed.declared_available_ids,
            "requested_ingredients": [names.get(i, "") for i in parsed.include_ingredient_ids],
            "forbidden": forbidden,
            "allow_generation": bool(allow_generation),
            "candidates": [
                {
                    **(self._ml_features(ev, parsed, ctx) if self.needs_features else {}),
                    "id": ev.candidate.recipe.id,
                    "name": ev.candidate.name,
                    "category": ev.candidate.category,
                    "total_time": ev.candidate.total_time,
                    "deterministic_score": round(ev.score.total, 1),
                    "contains_requested": ev.matched_request,
                    "ingredients": [
                        {"name": s.required.name, "status": s.status, "optional": s.required.is_optional}
                        for s in ev.availability.items
                    ],
                }
                for ev in candidates
            ],
        }
        try:
            ranking, meta = client.structured("rank", RANK_SYSTEM, payload, RankingResponse)
        except LLMError as exc:
            self._fail(exc)
            return None
        self.llm_cached = self.llm_cached or meta.cached
        return ranking

    def _ranking_source(self, ranking) -> str:
        if not ranking:
            return "algorithm"
        if self.llm_status == "demo":
            return "demo"
        return "ml" if self.provider_kind == "ml" else "llm"

    def _ml_features(self, ev: Evaluation, parsed: ParsedQuery, ctx: UserContext) -> dict:
        """Feature vector + display facts for the local ML ranker (computed by the same code as in training)."""
        from .engine import CATEGORY_LABELS
        from .ml.features import core_ingredient_ids, features_from_evaluation, taste_from_context

        if self._taste is None:
            self._core_ids = core_ingredient_ids()
            self._taste = taste_from_context(ctx, self._core_ids)
        return {
            "features": features_from_evaluation(ev, parsed, self._taste, self._core_ids),
            "category_label": CATEGORY_LABELS.get(ev.candidate.category, ev.candidate.category),
            "time_limit": ev.time_limit,
        }

    def _substitution_tip(self, ev: Evaluation, ctx: UserContext, profile) -> str | None:
        """For the local ML ranking: suggest a diet-safe substitute that is already in the pantry for one
        missing ingredient (every substitute passes catalog.dietary)."""
        from apps.catalog.substitutions import pantry_substitution_tip

        return pantry_substitution_tip(ev, ctx, profile)

    def _build_results(self, candidates, ranking, ctx, parsed, profile, servings, excluded) -> tuple[list[dict], list[str]]:
        warnings: list[str] = []
        blend = self.rank_blend if self.rank_blend is not None else settings.RECOMMENDATION_LLM_BLEND
        source = self._ranking_source(ranking)
        by_id = {ev.candidate.recipe.id: ev for ev in candidates}
        llm_info: dict[int, tuple[int, str | None, str | None, object]] = {}
        if ranking:
            seen = set()
            ordered = sorted(ranking.ranked, key=lambda r: r.rank)
            for item in ordered:
                if item.recipe_id not in by_id or item.recipe_id in seen:
                    if item.recipe_id not in by_id:
                        warnings.append("ШІ послався на рецепт поза списком кандидатів — його проігноровано.")
                    continue
                seen.add(item.recipe_id)
                reason, f1 = strip_unsupported_claims(item.reason)
                tips, f2 = strip_unsupported_claims(item.adaptation_tips)
                if f1 or f2:
                    warnings.append("Видалено неперевірене твердження ШІ щодо безпеки.")
                llm_info[item.recipe_id] = (len(llm_info) + 1, reason, tips, item)

        results = []
        n_ranked = max(1, len(llm_info))
        for ev in candidates:
            rid = ev.candidate.recipe.id
            if rid in llm_info:
                rank, reason, tips, item = llm_info[rid]
                llm_score = 100 * (1 - (rank - 1) / n_ranked)
                final = (1 - blend) * ev.score.total + blend * llm_score
                if source == "ml" and not tips:
                    tips = self._substitution_tip(ev, ctx, profile)
                results.append(serialize_evaluation(
                    ev, reason=reason, adaptation_tips=tips, final_score=final, llm_rank=rank, ranking_source=source,
                    reason_source="ml" if source == "ml" else "llm",
                    ml_factors=[f.model_dump() for f in item.factors] if source == "ml" else None,
                    model_score=item.model_score if source == "ml" else None))
            elif ranking:
                final = (1 - blend) * ev.score.total
                results.append(serialize_evaluation(ev, final_score=final))
            else:
                results.append(serialize_evaluation(ev))
        results.sort(key=lambda r: r["score"]["final"], reverse=True)
        results = results[: settings.RECOMMENDATION_MAX_RESULTS]

        if ranking and ranking.generated:
            for idx, gen in enumerate(ranking.generated[:2]):
                item, reason = self._validate_generated(idx, gen, ctx, parsed, profile, servings)
                if item is None:
                    excluded.append({"name": gen.name, "reason": reason})
                    warnings.append(f"Згенерований рецепт «{gen.name}» відхилено: {reason}")
                else:
                    results.append(item)
        return results, warnings

    # ------------------------------------------------------------------ generated recipes
    def _validate_generated(self, idx: int, gen: GeneratedRecipe, ctx: UserContext, parsed: ParsedQuery,
                            profile, servings) -> tuple[dict | None, str]:
        resolved_ids: list[int | None] = []
        for gi in gen.ingredients:
            resolved_ids.append(ctx.index.resolve(gi.name))
        ing_objs = facts_for_ids([i for i in resolved_ids if i])

        required: list[RequiredIngredient] = []
        facts: list[IngredientFacts] = []
        seen: set[int] = set()
        item_warnings: list[str] = []
        for gi, ing_id in zip(gen.ingredients, resolved_ids):
            if ing_id and ing_id in seen:
                continue
            if gi.quantity is not None and gi.unit is None:
                return None, f"для «{gi.name}» вказано кількість без одиниці виміру."
            if ing_id:
                seen.add(ing_id)
                ing = ing_objs[ing_id]
                facts.append(facts_for_ingredient(ing))
                required.append(RequiredIngredient(
                    name=ing.name, ingredient_id=ing.id,
                    quantity=Decimal(str(gi.quantity)) if gi.quantity is not None else None,
                    unit=gi.unit if gi.quantity is not None else None,
                    grams_per_piece=ing.grams_per_piece, density_g_per_ml=ing.density_g_per_ml,
                    assumed_available=ing.assumed_available,
                ))
            else:
                facts.append(IngredientFacts(name=gi.name))
                required.append(RequiredIngredient(
                    name=gi.name, ingredient_id=None,
                    quantity=Decimal(str(gi.quantity)) if gi.quantity is not None else None,
                    unit=gi.unit if gi.quantity is not None else None,
                ))
                item_warnings.append(f"Інгредієнт «{gi.name}» не розпізнано — склад не перевірено.")

        # Consistency: steps / title must not mention ingredients that violate restrictions,
        # and should not mention ingredients missing from the list.
        listed = {r.ingredient_id for r in required if r.ingredient_id}
        mentioned: set[int] = set()
        for text in [gen.name, gen.description, *gen.steps]:
            mentioned.update(i for i, _ in ctx.index.find_in_text(text))
        unlisted = mentioned - listed
        if unlisted:
            extra = facts_for_ids(list(unlisted))
            extra_verdict = evaluate([facts_for_ingredient(extra[i]) for i in unlisted if i in extra], profile)
            if extra_verdict.violations:
                return None, "у кроках згадано заборонений інгредієнт, якого немає у списку."
            names = [extra[i].name for i in unlisted if i in extra and not extra[i].assumed_available]
            if names:
                item_warnings.append("У кроках згадано інгредієнти поза списком: " + ", ".join(names) + ".")

        if parsed.max_time and gen.total_time_minutes > parsed.max_time * 1.1:
            return None, f"час приготування ({gen.total_time_minutes} хв) перевищує ліміт {parsed.max_time} хв."

        cand = Candidate(
            key=f"generated-{idx + 1}", source="generated", name=gen.name, description=gen.description,
            category=gen.category, difficulty=gen.difficulty, prep_time=None, cook_time=None,
            total_time=gen.total_time_minutes, servings=gen.servings, steps=gen.steps, required=required,
            facts=facts, provenance="llm_generated", is_verified=False,
        )
        ev = evaluate_candidate(cand, ctx, parsed, profile, servings)
        if ev.verdict.blocks_recommendation:
            issue = (ev.verdict.violations or ev.verdict.uncertainties)[0]
            return None, issue.message
        reason, flagged = strip_unsupported_claims(gen.reason)
        if flagged:
            item_warnings.append("Видалено неперевірене твердження ШІ щодо безпеки.")
        item_warnings.insert(0, "Рецепт згенеровано ШІ і він не проходив ручної перевірки. Склад перевірено автоматично.")
        return serialize_evaluation(ev, reason=reason, warnings=item_warnings,
                                    ranking_source="llm" if self.llm_status == "ok" else "demo"), ""

    # ------------------------------------------------------------------ description
    def _describe_constraints(self, parsed: ParsedQuery, ctx: UserContext, profile) -> dict:
        names = ctx.index.names
        return {
            "max_time": parsed.max_time,
            "categories": parsed.categories,
            "include_ingredients": [names.get(i, "") for i in parsed.include_ingredient_ids],
            "declared_available": [names.get(i, "") for i in parsed.declared_available_ids],
            "exclude_ingredients": [names.get(i, "") for i in parsed.exclude_ingredient_ids],
            "query_restrictions": [QUERY_RESTRICTION_LABELS.get(c, c) for c in parsed.restriction_codes],
            "profile_restrictions": [r.name for r in ctx.profile.rules],
            "preferences": parsed.preferences,
            "servings": parsed.servings,
            "unresolved_ingredients": parsed.unresolved_ingredients,
            "has_allergies": profile.has_allergies,
        }


VALID_UNITS = {u.value for u in Unit}
