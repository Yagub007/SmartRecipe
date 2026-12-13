"""Deterministic extraction of numeric constraints from Ukrainian requests.

Numbers are not a classification problem, so time limits and servings are extracted with patterns
that understand digits, Ukrainian number words («двадцять хвилин», «на трьох», «нас шестеро»)
and idioms («півгодини», «півтори години», «годинку»).
"""
from __future__ import annotations

import re

from apps.catalog.normalization import normalize_name

_A = "ʼ"  # normalize_name() unifies every apostrophe to U+02BC

NUMBER_WORDS = {
    "один": 1, "одну": 1, "одна": 1, "два": 2, "дві": 2, "три": 3, "чотири": 4, f"пʼять": 5, "шість": 6,
    "сім": 7, "вісім": 8, f"девʼять": 9, "десять": 10, f"пʼятнадцять": 15, "двадцять": 20, "тридцять": 30,
    "сорок": 40, f"пʼятдесят": 50, "шістдесят": 60, f"девʼяносто": 90,
}
SERVING_WORDS = {  # «на двох», «для трьох»
    "одного": 1, "одну": 1, "двох": 2, "трьох": 3, "чотирьох": 4, f"пʼятьох": 5, f"пʼятьох": 5,
    "шістьох": 6, "сімох": 7, "сімох": 7, "вісьмох": 8,
}
COLLECTIVE_WORDS = {  # «нас троє», «удвох»
    "удвох": 2, "вдвох": 2, "двоє": 2, "троє": 3, "четверо": 4, f"пʼятеро": 5, "шестеро": 6, "семеро": 7, "восьмеро": 8,
}

_NUM = r"(\d{1,3})"
_WORDNUM = "(" + "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True)) + ")"


def _word_number(text: str) -> int | None:
    """«двадцять пʼять» → 25, «сорок» → 40."""
    parts = text.split()
    total = 0
    for p in parts:
        if p not in NUMBER_WORDS:
            return None
        total += NUMBER_WORDS[p]
    return total or None


def extract_time(text: str) -> int | None:
    t = normalize_name(text)
    if not t:
        return None
    m = re.search(_NUM + r"\s*(?:хв|хвилин\w*|min)\b", t)
    if m:
        return int(m.group(1))
    m = re.search(r"хвилин\w*\s+(?:за\s+|на\s+)?" + _NUM, t)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d{1,2}(?:\s\d)?)\s*(?:год|годин\w*)\b", t)
    if m:
        return int(float(m.group(1).replace(" ", ".")) * 60)
    if re.search(r"\bпівтори\s+годин", t):
        return 90
    if re.search(r"\bпів\s*годин", t):
        return 30
    if re.search(r"\bчверть\s+годин", t):
        return 15
    m = re.search(_WORDNUM + r"(?:\s+" + _WORDNUM + r")?\s+годин", t)
    if m:
        n = _word_number(" ".join(g for g in m.groups() if g))
        if n:
            return n * 60
    m = re.search(_WORDNUM + r"(?:\s+" + _WORDNUM + r")?\s+хвилин", t)
    if m:
        return _word_number(" ".join(g for g in m.groups() if g))
    if re.search(r"\bгодин(?:у|ку|а|и)\b", t):
        return 60
    return None


def extract_servings(text: str) -> int | None:
    t = normalize_name(text)
    if not t:
        return None
    m = re.search(r"(?:на|для)\s+" + _NUM + r"\s*(?:ос|порц|люд|персон|чол|гост)", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:на|для)\s+" + _WORDNUM + r"\s+(?:ос|порц|люд|персон|чол|гост)", t)
    if m:
        return NUMBER_WORDS[m.group(1)]
    m = re.search(_NUM + r"\s*(?:порці|порцій|порція)", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\bнас\s+(?:буде\s+)?" + _NUM + r"\b", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:на|для)\s+(" + "|".join(SERVING_WORDS) + r")\b", t)
    if m:
        return SERVING_WORDS[m.group(1)]
    for word, n in COLLECTIVE_WORDS.items():
        if re.search(rf"\b{word}\b", t):
            return n
    return None
