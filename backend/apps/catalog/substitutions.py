"""«Чим замінити»: ingredient substitutions that respect the user's restrictions.

Candidates come from the curated ``IngredientSubstitution`` table. A substitute is offered ONLY if
``dietary.evaluate([substitute], profile)`` returns ``compatible`` (or ``no_restrictions`` when the
profile is empty) — i.e. it violates nothing AND nothing about it is uncertain. «May contain» traces
or incomplete allergen data are therefore never offered as a replacement.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from .dietary import DietProfile, evaluate, facts_for_ingredient
from .models import Ingredient, IngredientSubstitution

SAFE_STATUSES = ("compatible", "no_restrictions")


def substitution_map(ingredient_ids) -> dict[int, list[IngredientSubstitution]]:
    out: dict[int, list[IngredientSubstitution]] = defaultdict(list)
    qs = (IngredientSubstitution.objects.filter(ingredient_id__in=list(ingredient_ids))
          .select_related("substitute").prefetch_related("substitute__allergens"))
    for s in qs:
        out[s.ingredient_id].append(s)
    return out


def is_safe_substitute(ingredient: Ingredient, profile: DietProfile) -> tuple[bool, str]:
    verdict = evaluate([facts_for_ingredient(ingredient)], profile)
    return verdict.status in SAFE_STATUSES, verdict.status


def safe_substitutes(ingredient_id: int, profile: DietProfile, pantry_ids=frozenset(),
                     subs: dict[int, list[IngredientSubstitution]] | None = None) -> list[dict]:
    subs = subs if subs is not None else substitution_map([ingredient_id])
    result = []
    for s in subs.get(ingredient_id, []):
        ok, status = is_safe_substitute(s.substitute, profile)
        if not ok:
            continue
        result.append({
            "ingredient_id": s.substitute_id,
            "name": s.substitute.name,
            "ratio": float(Decimal(s.ratio).normalize()),
            "note": s.note,
            "in_pantry": s.substitute_id in pantry_ids,
            "diet_status": status,
        })
    # what the user already has first
    result.sort(key=lambda r: not r["in_pantry"])
    return result


def substitutions_for_recipe(candidate, profile: DietProfile, pantry_ids) -> list[dict]:
    """One entry per recipe ingredient that either must be replaced (violates the profile) or has
    at least one safe substitute."""
    ids = [r.ingredient_id for r in candidate.required if r.ingredient_id]
    subs = substitution_map(ids)
    items = []
    for req, fact in zip(candidate.required, candidate.facts):
        if not req.ingredient_id or req.assumed_available:
            continue
        verdict = evaluate([fact], profile)
        conflict = verdict.status == "incompatible" or verdict.blocks_recommendation
        safe = safe_substitutes(req.ingredient_id, profile, pantry_ids, subs)
        if not safe and not conflict:
            continue
        items.append({
            "ingredient_id": req.ingredient_id,
            "name": req.name,
            "is_optional": req.is_optional,
            "needs_replacement": conflict,
            "reason": (verdict.violations or verdict.uncertainties)[0].message if conflict else None,
            "in_pantry": req.ingredient_id in pantry_ids,
            "substitutes": safe,
            "no_safe_substitute": conflict and not safe,
        })
    items.sort(key=lambda i: (not i["needs_replacement"], i["in_pantry"], i["name"]))
    return items


def pantry_substitution_tip(ev, ctx, profile: DietProfile) -> str | None:
    """Short tip for a recommendation: a missing ingredient can be replaced by a safe one already in the pantry."""
    missing = [m.required for m in ev.availability.missing if m.required.ingredient_id]
    if not missing or not ctx.pantry:
        return None
    subs = substitution_map([m.ingredient_id for m in missing])
    for req in missing:
        for s in safe_substitutes(req.ingredient_id, profile, frozenset(ctx.pantry), subs):
            if s["in_pantry"]:
                return f"Немає «{req.name.lower()}»? Можна замінити на «{s['name'].lower()}», що вже є у вас ({s['note']})."
    return None
