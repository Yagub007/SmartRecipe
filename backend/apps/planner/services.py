"""Meal-plan generation and the combined shopping list.

Generation: for every empty slot of the week, eligible recipes (dietary hard filter first) are scored for
the slot's meal categories by the deterministic engine and — when the model file exists — re-ranked by
the learned ranker with the user's taste profile. A recipe is not repeated within the week while there are
alternatives, and never on two consecutive days.

Shopping list: required ingredients of all planned recipes, scaled to the planned servings, summed per
ingredient with safe unit conversions (never guessed), minus what the pantry already holds.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from apps.catalog.units import ConversionError, convert, humanize, round_qty
from apps.recommendations.engine import (
    candidate_from_recipe,
    evaluate_candidate,
    load_user_context,
    recipe_queryset_for,
)
from apps.recommendations.query_parser import ParsedQuery

from .models import MealPlanEntry, MealSlot

SLOT_CATEGORIES = {
    MealSlot.BREAKFAST: ["breakfast"],
    MealSlot.LUNCH: ["soup", "main", "salad"],
    MealSlot.DINNER: ["main", "salad", "side"],
    MealSlot.SNACK: ["snack", "dessert", "salad"],
}
WEEKDAYS = ["Понеділок", "Вівторок", "Середа", "Четвер", "Пʼятниця", "Субота", "Неділя"]


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def parse_week(value: str | None) -> date:
    if not value:
        return week_start(date.today())
    try:
        return week_start(date.fromisoformat(value))
    except ValueError:
        from rest_framework.exceptions import ValidationError

        raise ValidationError({"week": "Дата має бути у форматі РРРР-ММ-ДД."}) from None


def week_entries(user, monday: date):
    return (MealPlanEntry.objects.filter(user=user, date__gte=monday, date__lt=monday + timedelta(days=7))
            .select_related("recipe"))


# ---------------------------------------------------------------- generation
def _ml_scorer(ctx):
    """Learned-ranker scores (model output) or None when the model is unavailable."""
    from apps.recommendations.ml.bundle import ModelUnavailable, load_bundle
    from apps.recommendations.ml.features import (
        add_query_features,
        core_ingredient_ids,
        features_from_evaluation,
        taste_from_context,
        vectorize,
    )

    try:
        model = load_bundle()["ranker"]["model"]
    except ModelUnavailable:
        return None
    core = core_ingredient_ids()
    taste = taste_from_context(ctx, core)

    def score(evs, parsed) -> list[float]:
        rows = add_query_features([features_from_evaluation(ev, parsed, taste, core) for ev in evs])
        return list(model.predict(vectorize(rows))) if rows else []

    return score


@dataclass
class GenerationResult:
    created: list[MealPlanEntry] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    ranking: str = "algorithm"


def generate_week(user, monday: date, meals: list[str], servings: int | None = None, replace: bool = False,
                  days: int = 7) -> GenerationResult:
    ctx = load_user_context(user)
    servings = servings or user.default_servings or 2
    recipes = list(recipe_queryset_for(user))
    existing = {(e.date, e.meal): e for e in week_entries(user, monday)}
    if replace:
        MealPlanEntry.objects.filter(id__in=[e.id for (d, m), e in existing.items() if m in meals]).delete()
        existing = {k: e for k, e in existing.items() if k[1] not in meals}

    scorer = _ml_scorer(ctx)
    result = GenerationResult(ranking="ml" if scorer else "algorithm")
    ranked_by_slot: dict[str, list[int]] = {}
    for meal in meals:
        parsed = ParsedQuery(categories=SLOT_CATEGORIES[meal])
        evs = []
        for r in recipes:
            ev = evaluate_candidate(candidate_from_recipe(r), ctx, parsed)
            if not ev.verdict.blocks_recommendation and r.category in SLOT_CATEGORIES[meal]:
                evs.append(ev)
        scores = scorer(evs, parsed) if scorer else [ev.score.total for ev in evs]
        order = sorted(range(len(evs)), key=lambda i: (-scores[i], -evs[i].score.total))
        ranked_by_slot[meal] = [evs[i].candidate.recipe.id for i in order]

    used: dict[int, int] = {}
    for e in existing.values():
        used[e.recipe_id] = used.get(e.recipe_id, 0) + 1
    by_day: dict[date, set[int]] = {}
    for (d, _), e in existing.items():
        by_day.setdefault(d, set()).add(e.recipe_id)

    recipe_by_id = {r.id: r for r in recipes}
    for offset in range(days):
        day = monday + timedelta(days=offset)
        for meal in meals:
            if (day, meal) in existing:
                continue
            options = ranked_by_slot.get(meal) or []
            if not options:
                result.skipped.append(f"{WEEKDAYS[offset]}: {MealSlot(meal).label.lower()} — немає відповідних рецептів")
                continue
            neighbours = by_day.get(day - timedelta(days=1), set()) | by_day.get(day, set())
            # least used first, then model / score order; avoid yesterday's and today's dishes
            pool = [rid for rid in options if rid not in neighbours] or options
            best = min(pool, key=lambda rid: (used.get(rid, 0), options.index(rid)))
            entry = MealPlanEntry.objects.create(user=user, date=day, meal=meal, recipe=recipe_by_id[best], servings=servings)
            result.created.append(entry)
            used[best] = used.get(best, 0) + 1
            by_day.setdefault(day, set()).add(best)
    return result


# ---------------------------------------------------------------- shopping list
@dataclass
class _Need:
    ingredient_id: int | None
    name: str
    conv: object  # RequiredIngredient (has grams_per_piece / density for conversions)
    unit: str | None = None
    total: Decimal | None = None
    to_taste: bool = False
    recipes: list[str] = field(default_factory=list)
    extra: list[tuple[Decimal, str]] = field(default_factory=list)  # amounts in units that cannot be converted


def aggregate_shopping_list(user, entries) -> list[dict]:
    ctx = load_user_context(user)
    needs: dict[int, _Need] = {}
    for e in entries:
        cand = candidate_from_recipe(e.recipe)
        scale = Decimal(e.servings) / Decimal(e.recipe.servings or 1)
        for req in cand.required:
            if req.is_optional or req.assumed_available or not req.ingredient_id:
                continue
            need = needs.setdefault(req.ingredient_id, _Need(req.ingredient_id, req.name, req))
            if e.recipe.name not in need.recipes:
                need.recipes.append(e.recipe.name)
            if req.quantity is None or not req.unit:
                need.to_taste = True
                continue
            qty = Decimal(req.quantity) * scale
            if need.unit is None:
                need.unit, need.total = req.unit, qty
                continue
            try:
                need.total += convert(qty, req.unit, need.unit, req)
            except ConversionError:
                need.extra.append((qty, req.unit))

    items = []
    for need in sorted(needs.values(), key=lambda n: n.name):
        pantry = ctx.pantry.get(need.ingredient_id)
        have = None
        have_known = pantry is not None
        if pantry is not None and need.unit:
            try:
                have = convert(pantry.quantity, pantry.unit, need.unit, need.conv)
            except ConversionError:
                have = None
        if need.total is None:  # only «за смаком»
            to_buy, status = None, "have" if have_known else "buy"
        elif have is None:
            to_buy, status = (None, "check") if have_known else (need.total, "buy")
        else:
            to_buy = max(Decimal(0), need.total - have)
            status = "have" if to_buy == 0 else "partial"
        items.append({
            "ingredient_id": need.ingredient_id,
            "name": need.name,
            "quantity": float(round_qty(need.total)) if need.total is not None else None,
            "unit": need.unit,
            "display": humanize(need.total, need.unit) + "".join(f" + {humanize(q, u)}" for q, u in need.extra),
            "in_pantry": float(round_qty(have)) if have is not None else None,
            "to_buy": float(round_qty(to_buy)) if to_buy is not None else None,
            "to_buy_display": (humanize(to_buy, need.unit) + "".join(f" + {humanize(q, u)}" for q, u in need.extra)) if to_buy else
                              ("—" if status == "have" else "перевірте кількість" if status == "check" else "за смаком"),
            "to_taste": need.to_taste,
            "status": status,  # buy | partial | have | check
            "recipes": need.recipes,
        })
    order = {"buy": 0, "partial": 1, "check": 2, "have": 3}
    items.sort(key=lambda i: (order[i["status"]], i["name"]))
    return items
