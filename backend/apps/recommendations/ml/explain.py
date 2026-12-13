"""Ukrainian explanations generated from the ranker's per-feature contributions (no free text).

Each feature with a large enough contribution is rendered by a fixed template filled with facts from
the deterministic evaluation (names of matched ingredients, number of items to buy, minutes…).
Templates never mention safety: allergen compatibility is shown separately by the dietary layer.
"""
from __future__ import annotations

from .features import FEATURE_LABELS, FEATURE_NAMES

MIN_SHARE = 0.04  # contributions smaller than this (in grade units) are not worth a sentence


def _plural(n: int, one: str, few: str, many: str) -> str:
    n100, n10 = n % 100, n % 10
    if 11 <= n100 <= 14:
        return many
    if n10 == 1:
        return one
    if 2 <= n10 <= 4:
        return few
    return many


def _positive(feature: str, f: dict, ctx: dict) -> str | None:
    matched = ctx.get("matched") or []
    if feature == "requested_share" and f["requested_share"] > 0:
        return "містить продукти з вашого запиту: " + ", ".join(n.lower() for n in matched) if matched else "відповідає вашому запиту"
    if feature == "category_match" and f["category_match"] > 0:
        return f"це саме {ctx.get('category_label', 'потрібний тип страви').lower()}, як ви просили"
    if feature == "pref_share" and f["pref_share"] > 0:
        return "відповідає вашим побажанням"
    if feature == "relevance" and f["relevance"] >= 0.5:
        return "добре відповідає запиту"
    if feature in ("coverage", "missing_count") and f["coverage"] >= 0:
        if f["missing_count"] == 0:
            return "усі потрібні продукти вже є"
        if f["coverage"] >= 0.5:
            return f"більшість продуктів уже є ({round(f['coverage'] * 100)}%)"
    if feature in ("time_ratio", "total_time"):
        if f["time_ratio"] >= 0 and f["time_ratio"] <= 1 and ctx.get("time_limit"):
            return f"вкладається у {ctx['time_limit']} хв"
        if ctx.get("total_time") and ctx["total_time"] <= 25:
            return f"готується лише {ctx['total_time']} хв"
    if feature == "expiring_used" and f["expiring_used"] > 0:
        return "використовує продукти, що скоро зіпсуються"
    if feature == "favorite" and f["favorite"] > 0:
        return "цей рецепт є у ваших збережених"
    if feature == "cooked" and f["cooked"] > 0:
        return "ви вже готували цю страву"
    if feature == "category_affinity" and f["category_affinity"] > 0:
        return f"ви часто обираєте страви категорії «{ctx.get('category_label', '')}»"
    if feature == "ingredient_affinity" and f["ingredient_affinity"] > 0:
        return "схожий на страви, які ви зберігали чи готували"
    if feature == "difficulty" and f["difficulty"] == 0:
        return "простий у приготуванні"
    if feature == "det_score":
        return "високий базовий бал відповідності"
    if feature == "det_gap" and f["det_gap"] >= -0.05:
        return "має один із найвищих базових балів серед варіантів"
    return None


def _negative(feature: str, f: dict, ctx: dict) -> str | None:
    if feature == "dismissed" and f["dismissed"] > 0:
        return "ви раніше позначали його як нецікавий"
    if feature in ("coverage", "missing_count") and f["missing_count"] > 0:
        n = int(f["missing_count"])
        return f"доведеться докупити {n} {_plural(n, 'продукт', 'продукти', 'продуктів')}"
    if feature in ("time_ratio", "total_time") and f["time_ratio"] > 1 and ctx.get("time_limit"):
        return f"готується довше за {ctx['time_limit']} хв"
    if feature == "requested_share" and 0 <= f["requested_share"] < 1:
        return "містить не всі продукти із запиту"
    if feature in ("category_affinity", "ingredient_affinity") and f[feature] < 0:
        return "менше схожий на ваші вподобання"
    if feature == "category_match" and f["category_match"] == 0:
        return "інший тип страви"
    return None


def explain(f: dict, contrib, ctx: dict, max_pos: int = 2) -> tuple[str, list[dict]]:
    """Returns (reason sentence, factors). ``factors`` = top contributions for the «Чому?» UI."""
    pairs = sorted(zip(FEATURE_NAMES, (float(c) for c in contrib)), key=lambda p: -abs(p[1]))
    factors = [{"feature": name, "label": FEATURE_LABELS[name], "contribution": round(c, 3)}
               for name, c in pairs[:5] if abs(c) >= MIN_SHARE / 2]

    positives: list[str] = []
    for name, c in sorted(pairs, key=lambda p: -p[1]):
        if c < MIN_SHARE or len(positives) >= max_pos:
            break
        text = _positive(name, f, ctx)
        if text and text not in positives:
            positives.append(text)
    negative = None
    for name, c in sorted(pairs, key=lambda p: p[1]):
        if c > -MIN_SHARE:
            break
        negative = _negative(name, f, ctx)
        if negative:
            break

    if positives:
        reason = "ML-модель обрала, бо " + " і ".join(positives) + "."
    else:
        reason = "ML-модель оцінила рецепт як прийнятний варіант для цього запиту."
    if negative:
        reason += " Мінус: " + negative + "."
    return reason, factors
