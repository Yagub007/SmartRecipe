"""Ranking features: the explainable score components + the user's interaction history.

The same function builds features at training time (simulated users) and at request time (real
users), so the model never sees a feature that is computed differently in production.

``-1`` marks "not applicable / unknown" (e.g. no time limit, empty pantry); tree models split on it.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

FEATURE_NAMES = [
    "det_score",            # deterministic score S / 100 (the baseline)
    "det_gap",              # S / 100 minus the best S among the candidates of this request (query-relative)
    "relevance",            # relevance component R
    "requested_share",      # h / n requested ingredients in the recipe
    "category_match",       # recipe category ∈ requested categories
    "pref_share",           # share of wishes («ситне», «легке»…) satisfied
    "coverage",             # pantry coverage A
    "missing_count",        # required ingredients to buy
    "time_ratio",           # total time / limit
    "total_time",           # hours
    "difficulty",           # 0 easy · 1 medium · 2 hard
    "expiring_used",        # pantry items that expire soon and are used
    "favorite",             # the recipe is in favourites
    "cooked",               # times cooked (≤ 3)
    "dismissed",            # marked as «не цікаво»
    "category_affinity",    # share of the user's positive history in this category (− dismissed share)
    "ingredient_affinity",  # cosine(recipe ingredients, user's taste vector from liked/dismissed recipes)
    "history_size",         # log(1 + positive interactions): how much the model can trust affinity
]

FEATURE_LABELS = {
    "det_score": "Базовий бал SmartRecipe",
    "det_gap": "Порівняно з іншими варіантами",
    "relevance": "Відповідність запиту",
    "requested_share": "Продукти із запиту",
    "category_match": "Тип страви",
    "pref_share": "Побажання",
    "coverage": "Наявність продуктів",
    "missing_count": "Що докупити",
    "time_ratio": "Час відносно ліміту",
    "total_time": "Тривалість",
    "difficulty": "Складність",
    "expiring_used": "Продукти, що псуються",
    "favorite": "У збережених",
    "cooked": "Вже готували",
    "dismissed": "Позначено «не цікаво»",
    "category_affinity": "Улюблені категорії",
    "ingredient_affinity": "Схожість на ваші вподобання",
    "history_size": "Обсяг історії",
}

DIFFICULTY = {"easy": 0.0, "medium": 1.0, "hard": 2.0}
NON_CORE_CATEGORIES = ("spices", "oils")


@dataclass
class TasteProfile:
    favorites: set[int] = field(default_factory=set)
    cooked: Counter = field(default_factory=Counter)
    dismissed: set[int] = field(default_factory=set)
    category_pos: Counter = field(default_factory=Counter)
    category_neg: Counter = field(default_factory=Counter)
    ingredient_weights: dict[int, float] = field(default_factory=dict)
    positives: float = 0.0
    negatives: float = 0.0

    def category_affinity(self, category: str) -> float:
        total = self.positives + self.negatives
        if not total:
            return 0.0
        return (self.category_pos[category] - self.category_neg[category]) / total

    def ingredient_affinity(self, ingredient_ids: set[int]) -> float:
        if not ingredient_ids or not self.ingredient_weights:
            return 0.0
        dot = sum(self.ingredient_weights.get(i, 0.0) for i in ingredient_ids)
        norm_w = math.sqrt(sum(w * w for w in self.ingredient_weights.values()))
        return dot / (math.sqrt(len(ingredient_ids)) * norm_w) if norm_w else 0.0


def build_taste(favorites: set[int], cooked: Counter, dismissed: set[int],
                recipe_info: dict[int, tuple[str, frozenset[int]]]) -> TasteProfile:
    """``recipe_info``: recipe id → (category, core ingredient ids). Positive signal: favourite (2) +
    cooked (1 per time, ≤ 3); negative: dismissed (1.5)."""
    taste = TasteProfile(favorites=set(favorites), cooked=Counter(cooked), dismissed=set(dismissed))
    weights: dict[int, float] = {}
    for rid in set(favorites) | set(cooked) | set(dismissed):
        info = recipe_info.get(rid)
        if not info:
            continue
        category, ingredients = info
        pos = 2.0 * (rid in favorites) + min(cooked.get(rid, 0), 3)
        neg = 1.5 if rid in dismissed else 0.0
        taste.positives += pos
        taste.negatives += neg
        taste.category_pos[category] += pos
        taste.category_neg[category] += neg
        for i in ingredients:
            weights[i] = weights.get(i, 0.0) + pos - neg
    taste.ingredient_weights = {i: w for i, w in weights.items() if w}
    return taste


def features_from_evaluation(ev, parsed, taste: TasteProfile, core_ids: set[int] | frozenset[int]) -> dict[str, float]:
    """``ev``: engine.Evaluation; ``parsed``: query_parser.ParsedQuery or None."""
    from ..engine import _preference_hits

    cand = ev.candidate
    comps = {c.key: c for c in ev.score.components}
    rel = comps.get("relevance")
    av = ev.availability
    pref_hits, pref_total = _preference_hits(cand, parsed)
    wanted = parsed.categories if parsed else []
    rid = cand.recipe.id if cand.recipe else None
    ingredients = {r.ingredient_id for r in cand.required if r.ingredient_id and r.ingredient_id in core_ids}
    return {
        "det_score": ev.score.total / 100.0,
        "relevance": rel.value if rel and rel.applicable else -1.0,
        "requested_share": len(ev.matched_request or []) / ev.requested_total if ev.requested_total else -1.0,
        "category_match": (1.0 if cand.category in wanted else 0.0) if wanted else -1.0,
        "pref_share": pref_hits / pref_total if pref_total else -1.0,
        "coverage": av.coverage if ev.pantry_known else -1.0,
        "missing_count": float(av.missing_count) if ev.pantry_known else -1.0,
        "time_ratio": cand.total_time / ev.time_limit if ev.time_limit else -1.0,
        "total_time": cand.total_time / 60.0,
        "difficulty": DIFFICULTY.get(cand.difficulty, 1.0),
        "expiring_used": float(av.expiring_used),
        "favorite": 1.0 if rid in taste.favorites else 0.0,
        "cooked": float(min(taste.cooked.get(rid, 0), 3)) if rid else 0.0,
        "dismissed": 1.0 if rid in taste.dismissed else 0.0,
        "category_affinity": taste.category_affinity(cand.category),
        "ingredient_affinity": taste.ingredient_affinity(ingredients),
        "history_size": math.log1p(taste.positives),
    }


def add_query_features(rows: list[dict[str, float]]) -> list[dict[str, float]]:
    """Features that depend on the whole candidate list of one request (in place)."""
    best = max((r["det_score"] for r in rows), default=0.0)
    for r in rows:
        r["det_gap"] = r["det_score"] - best
    return rows


def vectorize(rows: list[dict[str, float]]):
    import numpy as np

    return np.array([[float(r.get(name, -1.0)) for name in FEATURE_NAMES] for r in rows], dtype=float)


# ---------------------------------------------------------------- runtime (DB) helpers
def core_ingredient_ids() -> frozenset[int]:
    """Ingredients that characterise a dish (no spices, oils or assumed basics such as water)."""
    from apps.catalog.models import Ingredient

    return frozenset(Ingredient.objects.exclude(category__in=NON_CORE_CATEGORIES).exclude(assumed_available=True)
                     .values_list("id", flat=True))


def recipe_info_for(recipe_ids, core_ids) -> dict[int, tuple[str, frozenset[int]]]:
    from apps.catalog.models import Recipe, RecipeIngredient

    info: dict[int, tuple[str, set[int]]] = {rid: (cat, set()) for rid, cat in
                                             Recipe.objects.filter(id__in=list(recipe_ids)).values_list("id", "category")}
    for rid, ing_id in RecipeIngredient.objects.filter(recipe_id__in=list(info)).values_list("recipe_id", "ingredient_id"):
        if ing_id in core_ids:
            info[rid][1].add(ing_id)
    return {rid: (cat, frozenset(ids)) for rid, (cat, ids) in info.items()}


def taste_from_context(ctx, core_ids) -> TasteProfile:
    """Taste profile of a real user from favourites / cooked / dismissed (only their own data)."""
    ids = set(ctx.favorites) | set(ctx.cooked) | set(ctx.dismissed)
    info = recipe_info_for(ids, core_ids) if ids else {}
    return build_taste(ctx.favorites, ctx.cooked, ctx.dismissed, info)
