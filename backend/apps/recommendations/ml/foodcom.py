"""Real-user training data: the Food.com «Recipes and User Interactions» dataset.

Source: Majumder et al., «Generating Personalized Recipes from Historical User Preferences», EMNLP 2019;
Kaggle: https://www.kaggle.com/datasets/shuyangli94/food-com-recipes-and-user-interactions
(231 637 recipes, 1.1 M ratings by 226 570 users, 2000–2018). The files are NOT redistributed with the project:
download them into ``settings.ML["DATA_DIR"]/foodcom/``:

* ``RAW_recipes.csv``       — required (id, minutes, tags, n_steps, ingredients…)
* ``RAW_interactions.csv``  — user_id, recipe_id, date, rating (0 = review without a rating), review
  (``interactions.parquet`` with user_id, recipe_id, date, rating is accepted instead)

How the data is used. Food.com has no requests and no pantries, so it teaches the part of ranking that
depends on a person's TASTE: for each user the ratings are ordered by date; the first 80 % form the history
(rating 5 → «favourite», 4 → «cooked», ≤ 2 → «dismissed»), and each later rating becomes one ranking query:
the recipe the user actually rated next among 19 recipes sampled by popularity that the user never rated.
Graded relevance: 5★ → 3, 4★ → 2, 1–3★ → 1, not rated → 0. Features are exactly ``features.FEATURE_NAMES``
(request and pantry features are «not applicable», as in a request without wishes and with an empty pantry).
"""
from __future__ import annotations

import ast
import csv
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from .features import build_taste
from .simulation import Session

TAG_CATEGORY = [  # first match wins
    ("breakfast", "breakfast"), ("soups-stews", "soup"), ("salads", "salad"), ("desserts", "dessert"),
    ("appetizers", "snack"), ("snacks", "snack"), ("side-dishes", "side"), ("main-dish", "main"),
]
SOURCE = {
    "name": "Food.com Recipes and User Interactions",
    "citation": "Majumder B. P. et al. Generating Personalized Recipes from Historical User Preferences. EMNLP 2019.",
    "url": "https://www.kaggle.com/datasets/shuyangli94/food-com-recipes-and-user-interactions",
}


@dataclass
class FoodRecipe:
    id: int
    category: str
    ingredients: frozenset[str]
    minutes: int
    n_steps: int


def data_dir() -> Path:
    return Path(settings.ML["DATA_DIR"]) / "foodcom"


def find_files(base: Path | None = None) -> tuple[Path, Path] | None:
    base = Path(base) if base else data_dir()
    recipes = base / "RAW_recipes.csv"
    for name in ("RAW_interactions.csv", "interactions.parquet"):
        inter = base / name
        if recipes.exists() and inter.exists():
            return recipes, inter
    return None


def category_from_tags(tags: list[str]) -> str:
    tagset = set(tags)
    for tag, category in TAG_CATEGORY:
        if tag in tagset:
            return category
    return "other"


def _parse_list(text: str) -> list[str]:
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return []
    return [str(v).strip().lower() for v in value] if isinstance(value, list) else []


def load_recipes(path: Path, only_ids: set[int] | None = None) -> dict[int, FoodRecipe]:
    csv.field_size_limit(1 << 30)
    out: dict[int, FoodRecipe] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                rid = int(row["id"])
            except (KeyError, ValueError):
                continue
            if only_ids is not None and rid not in only_ids:
                continue
            try:
                minutes = int(float(row.get("minutes") or 0))
                n_steps = int(float(row.get("n_steps") or 0))
            except ValueError:
                minutes, n_steps = 0, 0
            out[rid] = FoodRecipe(rid, category_from_tags(_parse_list(row.get("tags", ""))),
                                  frozenset(_parse_list(row.get("ingredients", ""))), minutes, n_steps)
    return out


def load_interactions(path: Path) -> list[tuple[int, int, str, int]]:
    """[(user_id, recipe_id, date, rating)] with rating 1..5 (0 = no rating → dropped)."""
    rows: list[tuple[int, int, str, int]] = []
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        t = pq.read_table(path, columns=["user_id", "recipe_id", "date", "rating"]).to_pydict()
        for u, r, d, s in zip(t["user_id"], t["recipe_id"], t["date"], t["rating"]):
            if s and s > 0:
                rows.append((int(u), int(r), str(d), int(s)))
        return rows
    csv.field_size_limit(1 << 30)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                rating = int(float(row["rating"]))
                if rating > 0:
                    rows.append((int(row["user_id"]), int(row["recipe_id"]), row["date"], rating))
            except (KeyError, ValueError):
                continue
    return rows


def _difficulty(n_steps: int) -> float:
    return 0.0 if n_steps <= 6 else 1.0 if n_steps <= 12 else 2.0


def features_for(recipe: FoodRecipe, taste) -> dict[str, float]:
    """Same feature space as features.features_from_evaluation for a request without wishes, pantry or time limit."""
    return {
        "det_score": 0.5, "det_gap": 0.0, "relevance": -1.0, "requested_share": -1.0, "category_match": -1.0,
        "pref_share": -1.0, "coverage": -1.0, "missing_count": -1.0, "time_ratio": -1.0,
        "total_time": min(recipe.minutes, 240) / 60.0,
        "difficulty": _difficulty(recipe.n_steps),
        "expiring_used": 0.0,
        "favorite": 1.0 if recipe.id in taste.favorites else 0.0,
        "cooked": float(min(taste.cooked.get(recipe.id, 0), 3)),
        "dismissed": 1.0 if recipe.id in taste.dismissed else 0.0,
        "category_affinity": taste.category_affinity(recipe.category),
        "ingredient_affinity": taste.ingredient_affinity(set(recipe.ingredients)),
        "history_size": math.log1p(taste.positives),
    }


GRADE = {5: 3.0, 4: 2.0, 3: 1.0, 2: 1.0, 1: 1.0}


def build_sessions(recipes: dict[int, FoodRecipe], interactions, *, seed: int = 42, min_ratings: int = 8,
                   max_users: int | None = 6000, positives_per_user: int = 3, negatives: int = 19) -> list[Session]:
    rng = random.Random(seed)
    by_user: dict[int, list[tuple[str, int, int]]] = defaultdict(list)
    popularity: Counter = Counter()
    for u, r, d, s in interactions:
        if r in recipes:
            by_user[u].append((d, r, s))
            popularity[r] += 1
    users = sorted(u for u, rows in by_user.items() if len(rows) >= min_ratings)
    rng.shuffle(users)
    if max_users:
        users = users[:max_users]
    pool = [r for r, c in popularity.items() if c >= 3]
    weights = [math.sqrt(popularity[r]) for r in pool]  # popularity-biased negatives: harder than uniform
    info = {r.id: (r.category, r.ingredients) for r in recipes.values()}
    # popularity baseline: number of ratings in the users' PAST (history part), never the held-out future
    past_pop: Counter = Counter()
    for rows in by_user.values():
        ordered = sorted(rows)
        for _, r, _ in ordered[: int(len(ordered) * 0.8)]:
            past_pop[r] += 1

    sessions: list[Session] = []
    for u in users:
        rows = sorted(by_user[u])
        cut = int(len(rows) * 0.8)
        history, future = rows[:cut], rows[cut:]
        favorites = {r for _, r, s in history if s == 5}
        cooked = Counter({r: 1 for _, r, s in history if s >= 4})
        dismissed = {r for _, r, s in history if s <= 2}
        taste = build_taste(favorites, cooked, dismissed, info)
        seen = {r for _, r, _ in rows}
        for k, (_, pos, rating) in enumerate(future[:positives_per_user]):
            cands = {pos}
            while len(cands) < negatives + 1:
                r = rng.choices(pool, weights=weights)[0]
                if r not in seen:
                    cands.add(r)
            order = list(cands)
            rng.shuffle(order)  # the positive must not sit at a fixed position (ties keep input order)
            sess = Session(user=f"fc:{u}", session=k)
            for rid in order:
                sess.recipe_ids.append(rid)
                sess.features.append(features_for(recipes[rid], taste))
                sess.labels.append(GRADE[rating] if rid == pos else 0.0)
                sess.popularity.append(float(past_pop[rid]))
            sessions.append(sess)
    return sessions


def load_sessions(base: Path | None = None, **kwargs) -> tuple[list[Session], dict]:
    files = find_files(base)
    if not files:
        return [], {}
    recipes_path, inter_path = files
    interactions = load_interactions(inter_path)
    ids = {r for _, r, _, _ in interactions}
    recipes = load_recipes(recipes_path, ids)
    sessions = build_sessions(recipes, interactions, **kwargs)
    cats = Counter(r.category for r in recipes.values())
    stats = {
        **SOURCE,
        "files": [recipes_path.name, inter_path.name],
        "ratings": len(interactions),
        "recipes": len(recipes),
        "users_used": len({s.user for s in sessions}),
        "sessions": len(sessions),
        "rows": sum(len(s.labels) for s in sessions),
        "categories": dict(cats.most_common()),
    }
    return sessions, stats
