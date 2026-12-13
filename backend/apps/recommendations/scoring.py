"""Explainable deterministic recommendation score.

    S = 100 · Σ_{k∈A} w_k · c_k / Σ_{k∈A} w_k ,   c_k ∈ [0, 1]

``A`` is the set of *applicable* components. A component that carries no information for this
request (no time limit, empty pantry, no interaction history, nothing expiring, no explicit wishes)
is excluded instead of handing every recipe the same free points. Before this change constant
components (time = 1, history = 0.5) made up ~20 of 100 points for every recipe and drowned the
user's actual request.

Components c_k:
    relevance     R  how well the recipe matches the request
                     with requested ingredients:  R = 0.7 · h/n + 0.3 · soft
                     (h of n requested ingredients are in the recipe; soft = mean of the category /
                     preference / difficulty signals, or h/n when there are none);
                     without requested ingredients: R = mean of the soft signals
    availability  A  (1/m) Σ_i min(1, have_i / need_i) over required, non-basic ingredients
                     (basics such as water are excluded so they cannot inflate the percentage)
    time          T  1 if t ≤ L,  max(0, 1 − (t − L)/L) otherwise          (L = time limit)
    history       H  clip(0.5 + 0.2·fav + 0.1·min(cooked,3) − 0.35·dismissed)
    freshness     F  min(1, e / 2)                         (e = expiring pantry items used)

The former separate "missing" component (1 − m/n) was removed: it measured the same thing as
availability and double-counted the pantry.

Dietary/allergy eligibility is NOT a component: it is a hard filter applied before scoring.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings

COMPONENT_LABELS = {
    "relevance": "Відповідність запиту",
    "availability": "Наявність продуктів",
    "time": "Час приготування",
    "history": "Ваша історія",
    "freshness": "Продукти, що скоро зіпсуються",
}
NEUTRAL_SCORE = 50.0


@dataclass
class ScoreInput:
    # pantry
    availability_coverage: float = 0.0
    required_count: int = 0
    missing_count: int = 0
    pantry_known: bool = True  # False → the pantry is empty and nothing was declared in the request
    # time
    total_time: int = 0
    time_limit: int | None = None
    # request relevance
    requested_hits: int = 0
    requested_total: int = 0
    category: str = ""
    wanted_categories: list[str] = field(default_factory=list)
    preference_hits: int = 0
    preference_total: int = 0
    difficulty: str = "easy"
    prefers_easy: bool = False
    # history
    has_history: bool = False
    favorite: bool = False
    cooked_count: int = 0
    dismissed: bool = False
    # freshness
    has_expiring: bool = False
    expiring_used: int = 0


@dataclass
class ScoreComponent:
    key: str
    value: float
    weight: float
    explanation: str
    applicable: bool = True

    @property
    def contribution(self) -> float:
        return self.value * self.weight if self.applicable else 0.0

    def as_dict(self, weight_sum: float) -> dict:
        w = self.weight / weight_sum if (self.applicable and weight_sum) else 0.0
        return {
            "key": self.key,
            "label": COMPONENT_LABELS[self.key],
            "applicable": self.applicable,
            "value": round(self.value, 3),
            "weight": round(w, 3),
            "contribution": round(100 * self.contribution / weight_sum, 1) if weight_sum else 0.0,
            "explanation": self.explanation,
        }


@dataclass
class ScoreResult:
    total: float
    components: list[ScoreComponent]
    weight_sum: float

    def component(self, key: str) -> ScoreComponent | None:
        return next((c for c in self.components if c.key == key), None)

    def as_dict(self) -> dict:
        return {"total": round(self.total, 1), "components": [c.as_dict(self.weight_sum) for c in self.components]}


def _clip(x: float) -> float:
    return max(0.0, min(1.0, x))


def relevance_component(inp: ScoreInput) -> tuple[float, str, bool]:
    soft: list[float] = []
    notes: list[str] = []
    if inp.wanted_categories:
        hit = inp.category in inp.wanted_categories
        soft.append(1.0 if hit else 0.0)
        notes.append("тип страви збігається" if hit else "інший тип страви")
    if inp.preference_total:
        soft.append(inp.preference_hits / inp.preference_total)
        notes.append("побажання враховано" if inp.preference_hits else "побажання не збігаються")
    if inp.prefers_easy:
        soft.append({"easy": 1.0, "medium": 0.5}.get(inp.difficulty, 0.0))
        notes.append("складність враховано")

    if inp.requested_total:
        share = inp.requested_hits / inp.requested_total
        soft_v = sum(soft) / len(soft) if soft else share
        value = 0.7 * share + 0.3 * soft_v
        if inp.requested_hits == 0:
            head = "Не містить жодного зі згаданих продуктів"
        elif inp.requested_hits == inp.requested_total:
            head = "Містить усі згадані у запиті продукти"
        else:
            head = f"Містить {inp.requested_hits} з {inp.requested_total} згаданих продуктів"
        return _clip(value), "; ".join([head, *notes]) + ".", True
    if soft:
        return _clip(sum(soft) / len(soft)), "; ".join(notes).capitalize() + ".", True
    return 0.0, "Особливих побажань у запиті немає — не враховується.", False


def availability_component(inp: ScoreInput) -> tuple[float, str, bool]:
    if not inp.pantry_known:
        return 0.0, "Кухня порожня — наявність продуктів не визначено, тому не враховується.", False
    if inp.required_count == 0:
        return 1.0, "Окрім базових продуктів нічого не потрібно.", True
    v = _clip(inp.availability_coverage)
    if inp.missing_count == 0:
        return v, "Усі потрібні продукти є.", True
    return v, f"Покрито {round(v * 100)}% потрібної кількості; бракує {inp.missing_count} з {inp.required_count}.", True


def time_component(inp: ScoreInput) -> tuple[float, str, bool]:
    if not inp.time_limit:
        return 1.0, f"Обмеження часу не задано ({inp.total_time} хв) — не враховується.", False
    if inp.total_time <= inp.time_limit:
        return 1.0, f"{inp.total_time} хв — вкладається у {inp.time_limit} хв.", True
    v = _clip(1 - (inp.total_time - inp.time_limit) / inp.time_limit)
    return v, f"{inp.total_time} хв — довше за бажані {inp.time_limit} хв.", True


def history_component(inp: ScoreInput) -> tuple[float, str, bool]:
    v = _clip(0.5 + 0.2 * inp.favorite + 0.1 * min(inp.cooked_count, 3) - 0.35 * inp.dismissed)
    if not inp.has_history:
        return v, "Історії взаємодій ще немає — не враховується.", False
    if inp.dismissed:
        return v, "Ви раніше позначали цей рецепт як нецікавий.", True
    if inp.favorite or inp.cooked_count:
        return v, "Ви вже зберігали або готували цю страву.", True
    return v, "Нейтрально: з цим рецептом ви ще не взаємодіяли.", True


def freshness_component(inp: ScoreInput) -> tuple[float, str, bool]:
    if not inp.has_expiring:
        return 0.0, "Немає продуктів, що скоро зіпсуються — не враховується.", False
    v = _clip(inp.expiring_used / 2)
    if inp.expiring_used:
        return v, f"Використовує {inp.expiring_used} продукт(и) з терміном, що спливає.", True
    return v, "Не використовує продуктів, що скоро зіпсуються.", True


COMPONENTS = {
    "relevance": relevance_component,
    "availability": availability_component,
    "time": time_component,
    "history": history_component,
    "freshness": freshness_component,
}


def compute_score(inp: ScoreInput, weights: dict[str, float] | None = None) -> ScoreResult:
    weights = weights or settings.RECOMMENDATION_WEIGHTS
    components = []
    for key, fn in COMPONENTS.items():
        w = float(weights.get(key, 0))
        if w < 0:
            raise ValueError("Weights must be non-negative")
        value, explanation, applicable = fn(inp)
        components.append(ScoreComponent(key, value, w, explanation, applicable and w > 0))
    weight_sum = sum(c.weight for c in components if c.applicable)
    if not weight_sum:
        return ScoreResult(total=NEUTRAL_SCORE, components=components, weight_sum=0.0)
    total = 100 * sum(c.contribution for c in components) / weight_sum
    return ScoreResult(total=total, components=components, weight_sum=weight_sum)
