"""Synthetic interaction dataset for the learning-to-rank model.

There is no real usage log for a coursework project, so users are SIMULATED over the real seeded
catalog, and every candidate is evaluated by the production code path (``engine.evaluate_candidate``:
dietary hard filter → availability → explainable score). Assumptions (documented in ARCHITECTURE.md):

* each user has a hidden taste: a preference per meal category ~ N(0, 0.8) and 4 loved / 3 disliked
  core ingredients;  base(r) = taste_cat[cat(r)] + 1.2 · Σ_i pref_i / √|core(r)|
* history = recipes the user engaged with (sampled ∝ exp(base)) — favourite / cooked — plus recipes
  that were shown at random — dismissed when disliked. Users with an empty history = cold start;
* each session has a random pantry (sometimes empty, some items expiring), sometimes a diet restriction,
  and a random request (ingredients, category, wishes, time limit) as the parser would produce;
* the hidden session utility of candidate r is
      U = base(r) + 2.2·requested_share + 1.0·category_match + 0.7·pref_share + α·1.3·coverage
          − λ·1.5·max(0, t/L − 1) + 0.35·expiring_used + ε,      ε ~ N(0, 0.45)
  with per-user sensitivities α, λ ~ U(0.5, 1.5);
* graded feedback by utility rank in the session: 3 = cooked (best), 2 = saved (next 2),
  1 = opened (next 3), 0 = ignored.

The baseline score S sees the request, pantry and time but only a coarse history signal, so any gain of the
learned model comes from (a) learning the trade-offs between components and (b) the taste features.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from apps.catalog.dietary import DietProfile, rule_from_model
from apps.catalog.models import DietaryRestriction
from apps.catalog.normalization import build_index

from ..availability import PantryEntry
from ..engine import UserContext, candidate_from_recipe, effective_profile, evaluate_candidate, recipe_queryset_for
from ..query_parser import ParsedQuery
from .features import add_query_features, build_taste, core_ingredient_ids, features_from_evaluation

PREF_CHOICES = ["ситне", "легке", "швидко", "просто"]
TIME_CHOICES = [15, 20, 30, 45, 60]


@dataclass
class Session:
    user: int
    session: int
    recipe_ids: list[int] = field(default_factory=list)
    features: list[dict] = field(default_factory=list)
    labels: list[float] = field(default_factory=list)
    popularity: list[float] = field(default_factory=list)  # only for real-data sessions (baseline)


@dataclass
class SimCatalog:
    candidates: list
    core_ids: frozenset[int]
    info: dict[int, tuple[str, frozenset[int]]]
    usage: dict[int, list[tuple[Decimal, str]]]
    rules: list
    index: object


def load_catalog() -> SimCatalog:
    recipes = list(recipe_queryset_for(None))
    candidates = [candidate_from_recipe(r) for r in recipes]
    core = core_ingredient_ids()
    info, usage = {}, {}
    for c in candidates:
        info[c.recipe.id] = (c.category, frozenset(r.ingredient_id for r in c.required if r.ingredient_id in core))
        for r in c.required:
            if r.ingredient_id and r.quantity is not None and r.unit:
                usage.setdefault(r.ingredient_id, []).append((Decimal(r.quantity), r.unit))
    rules = [rule_from_model(r) for r in DietaryRestriction.objects.all()]
    return SimCatalog(candidates, core, info, usage, rules, build_index())


def simulate(n_users: int = 200, sessions_per_user: int = 4, seed: int = 42, catalog: SimCatalog | None = None) -> list[Session]:
    rng = random.Random(seed)
    cat = catalog or load_catalog()
    core_list = sorted(cat.core_ids & set(cat.usage))
    categories = sorted({c.category for c in cat.candidates})
    sessions: list[Session] = []
    today = date.today()

    for u in range(n_users):
        taste_cat = {c: rng.gauss(0, 0.8) for c in categories}
        picks = rng.sample(core_list, 7)
        ing_pref = {i: 1.0 for i in picks[:4]} | {i: -1.2 for i in picks[4:]}
        alpha, lam = rng.uniform(0.5, 1.5), rng.uniform(0.5, 1.5)

        def base(rid: int) -> float:
            c, ings = cat.info[rid]
            like = sum(ing_pref.get(i, 0.0) for i in ings) / math.sqrt(max(1, len(ings)))
            return taste_cat[c] + 1.2 * like

        rids = [c.recipe.id for c in cat.candidates]
        # --- history
        favorites, dismissed, cooked = set(), set(), Counter()
        n_hist = rng.choice([0, 0, 2, 4, 6, 8, 10, 12])
        if n_hist:
            weights = [math.exp(2.0 * base(r)) for r in rids]  # people save / cook what they like
            engaged = set()
            while len(engaged) < min(n_hist // 2 + 1, len(rids)):
                engaged.add(rng.choices(rids, weights=weights)[0])
            for r in engaged:
                if base(r) > 0.3 and rng.random() < 0.6:
                    favorites.add(r)
                if rng.random() < 0.75:
                    cooked[r] += rng.randint(1, 3)
            for r in rng.sample(rids, n_hist // 2):
                if r not in engaged and base(r) < 0 and rng.random() < 0.7:
                    dismissed.add(r)
        taste = build_taste(favorites, cooked, dismissed, cat.info)
        profile = DietProfile(rules=[rng.choice(cat.rules)]) if rng.random() < 0.25 else DietProfile()

        for s in range(sessions_per_user):
            # --- pantry
            pantry: dict[int, PantryEntry] = {}
            if rng.random() > 0.15:
                for ing_id in rng.sample(core_list, rng.randint(6, 16)):
                    qty, unit = rng.choice(cat.usage[ing_id])
                    expires = today + timedelta(days=rng.randint(0, 2)) if rng.random() < 0.15 else None
                    pantry[ing_id] = PantryEntry(ing_id, (qty * Decimal(str(round(rng.uniform(0.3, 3), 2)))), unit, expires)
            # --- request
            parsed = ParsedQuery()
            if rng.random() < 0.45:
                _, ings = cat.info[rng.choice(rids)]
                if ings:
                    parsed.include_ingredient_ids = rng.sample(sorted(ings), min(len(ings), rng.randint(1, 2)))
                    if rng.random() < 0.25:
                        parsed.declared_available_ids = list(parsed.include_ingredient_ids)
            if rng.random() < 0.4:
                parsed.categories = [rng.choice(categories)]
            if rng.random() < 0.3:
                parsed.preferences = [rng.choice(PREF_CHOICES)]
            if rng.random() < 0.35:
                parsed.max_time = rng.choice(TIME_CHOICES)

            ctx = UserContext(user=None, profile=profile, pantry=pantry, favorites=favorites, cooked=cooked,
                              dismissed=dismissed, index=cat.index)
            eff = effective_profile(ctx, parsed)
            evs = []
            for cand in cat.candidates:
                if parsed.max_time and cand.total_time > parsed.max_time * 2:
                    continue
                ev = evaluate_candidate(cand, ctx, parsed, eff)
                if not ev.verdict.blocks_recommendation:
                    evs.append(ev)
            if parsed.include_ingredient_ids and any(ev.matches_request for ev in evs):
                evs = [ev for ev in evs if ev.matches_request]
            if len(evs) < 2:
                continue

            sess = Session(user=u, session=s)
            utilities = []
            for ev in evs:
                f = features_from_evaluation(ev, parsed, taste, cat.core_ids)
                rid = ev.candidate.recipe.id
                util = base(rid)
                util += 2.2 * max(0.0, f["requested_share"]) + 1.0 * max(0.0, f["category_match"])
                util += 0.7 * max(0.0, f["pref_share"]) + alpha * 1.3 * max(0.0, f["coverage"])
                if f["time_ratio"] > 1:
                    util -= lam * 1.5 * (f["time_ratio"] - 1)
                util += 0.35 * f["expiring_used"] + rng.gauss(0, 0.45)
                utilities.append(util)
                sess.recipe_ids.append(rid)
                sess.features.append(f)
            add_query_features(sess.features)
            order = sorted(range(len(evs)), key=lambda i: -utilities[i])
            grades = [0.0] * len(evs)
            for pos, i in enumerate(order):
                grades[i] = 3.0 if pos == 0 else 2.0 if pos < 3 else 1.0 if pos < 6 else 0.0
            sess.labels = grades
            sessions.append(sess)
    return sessions
