"""Deterministic recommendation engine: shared by the recipe API, featured picks and the LLM pipeline."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Prefetch, Q

from apps.catalog.dietary import (
    DietProfile,
    DietVerdict,
    IngredientFacts,
    RestrictionRule,
    evaluate,
    facts_for_ingredient,
    profile_for_user,
)
from apps.catalog.models import Ingredient, Recipe, RecipeIngredient, RecipeInteraction
from apps.catalog.normalization import IngredientIndex, build_index, normalize_name
from apps.pantry.models import UserIngredient

from .availability import AvailabilityReport, PantryEntry, RequiredIngredient, check_availability
from .query_parser import QUERY_RESTRICTION_LABELS, QUERY_RESTRICTIONS, ParsedQuery
from .scoring import ScoreInput, ScoreResult, compute_score

CATEGORY_LABELS = dict(Recipe._meta.get_field("category").choices)
DIFFICULTY_LABELS = dict(Recipe._meta.get_field("difficulty").choices)


@dataclass
class Candidate:
    key: str
    source: str  # catalog | generated
    name: str
    description: str
    category: str
    difficulty: str
    prep_time: int | None
    cook_time: int | None
    total_time: int
    servings: int
    steps: list[str]
    required: list[RequiredIngredient]
    facts: list[IngredientFacts]
    tags: list[str] = field(default_factory=list)
    recipe: Recipe | None = None
    image_url: str = ""
    provenance: str = "curated"
    is_verified: bool = True


@dataclass
class UserContext:
    user: object
    profile: DietProfile
    pantry: dict[int, PantryEntry]
    favorites: set[int]
    cooked: Counter
    dismissed: set[int]
    index: IngredientIndex
    preferred_time: int | None = None

    @property
    def pantry_empty(self) -> bool:
        return not self.pantry

    @property
    def has_history(self) -> bool:
        return bool(self.favorites or self.cooked or self.dismissed)

    @property
    def has_expiring(self) -> bool:
        from datetime import date, timedelta

        limit = date.today() + timedelta(days=3)
        return any(e.expires_at and e.expires_at <= limit for e in self.pantry.values())


@dataclass
class Evaluation:
    candidate: Candidate
    verdict: DietVerdict
    availability: AvailabilityReport
    score: ScoreResult
    omitted_optional: list[str] = field(default_factory=list)
    # names of ingredients from the request that this recipe contains; None = request named none
    matched_request: list[str] | None = None
    requested_total: int = 0
    time_limit: int | None = None
    pantry_known: bool = True

    @property
    def matches_request(self) -> bool | None:
        if self.matched_request is None:
            return None
        return bool(self.matched_request)


def recipe_queryset_for(user):
    """Verified catalog recipes plus the user's own private recipes. Never other users' private data."""
    ingredient_qs = RecipeIngredient.objects.select_related("ingredient").prefetch_related("ingredient__allergens")
    visible = Q(is_verified=True, owner__isnull=True)
    if user is not None and user.is_authenticated:
        visible |= Q(owner=user)
    return Recipe.objects.filter(visible).prefetch_related(Prefetch("ingredients", queryset=ingredient_qs))


def candidate_from_recipe(recipe: Recipe) -> Candidate:
    required, facts = [], []
    for ri in recipe.ingredients.all():
        ing = ri.ingredient
        required.append(RequiredIngredient(
            name=ing.name, ingredient_id=ing.id, quantity=ri.quantity, unit=ri.unit, is_optional=ri.is_optional,
            note=ri.note, grams_per_piece=ing.grams_per_piece, density_g_per_ml=ing.density_g_per_ml,
            assumed_available=ing.assumed_available,
        ))
        facts.append(facts_for_ingredient(ing))
    return Candidate(
        key=f"recipe-{recipe.id}", source="catalog", name=recipe.name, description=recipe.description,
        category=recipe.category, difficulty=recipe.difficulty, prep_time=recipe.prep_time, cook_time=recipe.cook_time,
        total_time=recipe.total_time, servings=recipe.servings, steps=list(recipe.instructions or []),
        required=required, facts=facts, tags=list(recipe.tags or []), recipe=recipe, image_url=recipe.image_url,
        provenance=recipe.provenance, is_verified=recipe.is_verified,
    )


def load_user_context(user) -> UserContext:
    pantry = {
        ui.ingredient_id: PantryEntry(ui.ingredient_id, ui.quantity, ui.unit, ui.expires_at)
        for ui in UserIngredient.objects.filter(user=user)
    }
    interactions = RecipeInteraction.objects.filter(user=user).values_list("recipe_id", "kind")
    cooked: Counter = Counter()
    dismissed: set[int] = set()
    for recipe_id, kind in interactions:
        if kind == "cooked":
            cooked[recipe_id] += 1
        elif kind == "dismiss":
            dismissed.add(recipe_id)
    favorites = set(user.favorites.values_list("recipe_id", flat=True))
    return UserContext(
        user=user, profile=profile_for_user(user), pantry=pantry, favorites=favorites, cooked=cooked,
        dismissed=dismissed, index=build_index(), preferred_time=user.preferred_cooking_time,
    )


def query_rules(parsed: ParsedQuery) -> list[RestrictionRule]:
    rules = []
    for code in parsed.restriction_codes:
        allergens, origins = QUERY_RESTRICTIONS[code]
        rules.append(RestrictionRule(code=f"query:{code}", name=f"{QUERY_RESTRICTION_LABELS.get(code, code)} (із запиту)",
                                     kind="diet", forbidden_allergens=frozenset(allergens), forbidden_origins=frozenset(origins)))
    return rules


def effective_profile(ctx: UserContext, parsed: ParsedQuery | None) -> DietProfile:
    if not parsed:
        return ctx.profile
    return ctx.profile.with_extra_rules(query_rules(parsed), {i: "dislike" for i in parsed.exclude_ingredient_ids})


HEARTY_CATEGORIES = ("main", "soup")
LIGHT_CATEGORIES = ("salad", "soup", "breakfast")


def _preference_hits(cand: Candidate, parsed: ParsedQuery | None) -> tuple[int, int]:
    """Soft preference words from the request ("ситне", "легке", "швидко"…)."""
    if not parsed or not parsed.preferences:
        return 0, 0
    haystack = normalize_name(" ".join([cand.name, cand.description, " ".join(cand.tags)]))
    hits = 0
    for pref in parsed.preferences:
        if pref == "ситне" and cand.category in HEARTY_CATEGORIES:
            hits += 1
        elif pref == "легке" and cand.category in LIGHT_CATEGORIES:
            hits += 1
        elif pref == "швидко" and cand.total_time <= 25:
            hits += 1
        elif normalize_name(pref)[:5] and normalize_name(pref)[:5] in haystack:
            hits += 1
    return hits, len(parsed.preferences)


def _requested_matches(cand: Candidate, parsed: ParsedQuery | None, names: dict[int, str]) -> list[str] | None:
    if not parsed or not parsed.include_ingredient_ids:
        return None
    recipe_ids = {r.ingredient_id for r in cand.required if r.ingredient_id}
    return [names.get(i, "") for i in parsed.include_ingredient_ids if i in recipe_ids]


def evaluate_candidate(
    cand: Candidate,
    ctx: UserContext,
    parsed: ParsedQuery | None = None,
    profile: DietProfile | None = None,
    servings: int | None = None,
    weights: dict | None = None,
) -> Evaluation:
    profile = profile or effective_profile(ctx, parsed)
    # Optional ingredients (garnish, "for serving") that conflict with restrictions are omitted
    # instead of disqualifying the whole recipe; the user is told explicitly.
    omitted: list[str] = []
    if not profile.is_empty and any(r.is_optional for r in cand.required):
        keep_req, keep_facts = [], []
        for req, fact in zip(cand.required, cand.facts):
            if req.is_optional and evaluate([fact], profile).blocks_recommendation:
                omitted.append(req.name)
                continue
            keep_req.append(req)
            keep_facts.append(fact)
        if omitted:
            cand = Candidate(**{**cand.__dict__, "required": keep_req, "facts": keep_facts})
    verdict = evaluate(cand.facts, profile)
    scale = Decimal(servings) / Decimal(cand.servings) if servings and cand.servings else Decimal(1)
    declared = set(parsed.declared_available_ids) if parsed else set()
    availability = check_availability(cand.required, ctx.pantry, scale=scale, declared=declared)
    pantry_known = not ctx.pantry_empty or bool(declared)
    pref_hits, pref_total = _preference_hits(cand, parsed)
    matched = _requested_matches(cand, parsed, ctx.index.names)
    recipe_id = cand.recipe.id if cand.recipe else None
    time_limit = (parsed.max_time if parsed and parsed.max_time else None) or ctx.preferred_time
    score = compute_score(
        ScoreInput(
            availability_coverage=availability.coverage,
            required_count=len(availability.counted_items),
            missing_count=availability.missing_count,
            pantry_known=pantry_known,
            total_time=cand.total_time,
            time_limit=time_limit,
            requested_hits=len(matched or []),
            requested_total=len(parsed.include_ingredient_ids) if parsed else 0,
            category=cand.category,
            wanted_categories=parsed.categories if parsed else [],
            preference_hits=pref_hits,
            preference_total=pref_total,
            difficulty=cand.difficulty,
            prefers_easy=bool(parsed and ("просто" in parsed.preferences or "швидко" in parsed.preferences)),
            has_history=ctx.has_history,
            favorite=recipe_id in ctx.favorites if recipe_id else False,
            cooked_count=ctx.cooked.get(recipe_id, 0) if recipe_id else 0,
            dismissed=recipe_id in ctx.dismissed if recipe_id else False,
            has_expiring=ctx.has_expiring,
            expiring_used=availability.expiring_used,
        ),
        weights=weights,
    )
    return Evaluation(cand, verdict, availability, score, omitted,
                      matched_request=matched, requested_total=len(parsed.include_ingredient_ids) if parsed else 0,
                      time_limit=time_limit, pantry_known=pantry_known)


def _ingredients_word(n: int) -> str:
    n100, n10 = n % 100, n % 10
    if 11 <= n100 <= 14:
        return "інгредієнтів"
    if n10 == 1:
        return "інгредієнт"
    if 2 <= n10 <= 4:
        return "інгредієнти"
    return "інгредієнтів"


def highlights(ev: Evaluation) -> list[str]:
    """Short, user-facing explanation lines (no formulas). The exact maths lives in score.components."""
    c, av = ev.candidate, ev.availability
    out: list[str] = []
    if ev.matched_request is not None:
        if ev.matched_request:
            names = ", ".join(n.lower() for n in ev.matched_request)
            out.append(f"Відповідає вашому запиту: {names}" if len(ev.matched_request) == ev.requested_total
                       else f"Частково відповідає запиту: {names}")
        else:
            out.append("Не містить продуктів, згаданих у запиті")
    rel = ev.score.component("relevance")
    if ev.matched_request is None and rel and rel.applicable and rel.value >= 0.75:
        out.append("Відповідає вашим побажанням")
    if not ev.pantry_known:
        n = len(av.counted_items)
        out.append(f"Потрібно {n} {_ingredients_word(n)} (наявність невідома)")
    elif av.missing_count == 0:
        out.append("Усі інгредієнти вже є")
    else:
        out.append(f"Потрібно докупити {av.missing_count} {_ingredients_word(av.missing_count)}")
    if ev.time_limit and c.total_time > ev.time_limit:
        out.append(f"Приготування — {c.total_time} хв (довше за {ev.time_limit} хв)")
    else:
        out.append(f"Приготування — {c.total_time} хв")
    if av.expiring_used:
        out.append("Використовує продукти, що скоро зіпсуються")
    return out


def deterministic_reason(ev: Evaluation) -> str:
    return ". ".join(highlights(ev)) + "."


def availability_summary(ev: Evaluation) -> dict:
    av = ev.availability
    counted = len(av.counted_items)
    return {
        "known": ev.pantry_known,
        "required": counted,
        "have": av.have_count if ev.pantry_known else None,
        "missing_count": av.missing_count if ev.pantry_known else None,
        "coverage": round(av.coverage, 3) if ev.pantry_known else None,
        "basic_count": len(av.required_items) - counted,
    }


def deterministic_reason(ev: Evaluation) -> str:
    av = ev.availability
    req = len(av.required_items)
    have = req - av.missing_count
    parts = [f"Є {have} з {req} основних інгредієнтів"]
    parts.append(f"{ev.candidate.total_time} хв")
    if av.expiring_used:
        parts.append("використовує продукти, що скоро зіпсуються")
    if av.missing_count:
        names = ", ".join(i.required.name.lower() for i in av.missing[:3])
        parts.append(f"докупити: {names}")
    return " · ".join(parts) + "."


def serialize_evaluation(ev: Evaluation, *, reason: str | None = None, adaptation_tips: str | None = None,
                         final_score: float | None = None, llm_rank: int | None = None, warnings: list[str] | None = None,
                         ranking_source: str = "algorithm", reason_source: str | None = None,
                         ml_factors: list[dict] | None = None, model_score: float | None = None) -> dict:
    c = ev.candidate
    items = [i.as_dict() for i in ev.availability.items]
    return {
        "key": c.key,
        "source": c.source,
        "recipe_id": c.recipe.id if c.recipe else None,
        "slug": c.recipe.slug if c.recipe else None,
        "name": c.name,
        "description": c.description,
        "category": c.category,
        "category_label": CATEGORY_LABELS.get(c.category, c.category),
        "difficulty": c.difficulty,
        "difficulty_label": DIFFICULTY_LABELS.get(c.difficulty, c.difficulty),
        "prep_time": c.prep_time,
        "cook_time": c.cook_time,
        "total_time": c.total_time,
        "servings": c.servings,
        "image_url": c.image_url or None,
        "provenance": c.provenance,
        "is_verified": c.is_verified,
        "ingredients": items,
        # Only what the pantry (or an explicit "у мене є…" in the request) confirms; never basics or wishes.
        "available_ingredients": [i["name"] for i in items if i["status"] in ("available", "unknown_quantity", "declared")],
        "missing_ingredients": [i["name"] for i in items if i["status"] in ("missing", "partial") and not i["is_optional"]],
        "basic_ingredients": [i["name"] for i in items if i["status"] == "assumed"],
        "availability": availability_summary(ev),
        "matches_request": ev.matches_request,
        "matched_request_ingredients": ev.matched_request or [],
        "highlights": highlights(ev),
        "steps": c.steps,
        "reason": reason or deterministic_reason(ev),
        "reason_source": reason_source or ("llm" if reason else "algorithm"),
        "ranking_source": ranking_source,
        "adaptation_tips": adaptation_tips,
        "diet": ev.verdict.as_dict(),
        "score": {
            "final": round(final_score if final_score is not None else ev.score.total, 1),
            "deterministic": round(ev.score.total, 1),
            "llm_rank": llm_rank,
            "model": round(model_score, 3) if model_score is not None else None,
            "components": ev.score.as_dict()["components"],
        },
        # per-feature contributions of the local ML ranker (empty for other sources)
        "ml_factors": ml_factors or [],
        "warnings": ([f"Не додавайте: {', '.join(n.lower() for n in ev.omitted_optional)} — необовʼязковий інгредієнт не відповідає вашим обмеженням."]
                     if ev.omitted_optional else []) + (warnings or []),
    }


def facts_for_ids(ids: list[int]) -> dict[int, Ingredient]:
    return {i.id: i for i in Ingredient.objects.filter(id__in=ids).prefetch_related("allergens")}
