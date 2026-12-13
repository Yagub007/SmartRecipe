"""Ingredient name normalisation and resolution (Ukrainian names, synonyms, plural forms).

Resolution strategy (first match wins):
1. exact normalised canonical name;
2. exact normalised alias (synonyms, explicit plural/case forms);
3. light Ukrainian stemming of every word, matched against stems of names/aliases
   (only when the stem is unambiguous — ambiguous stems resolve to nothing).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_APOSTROPHES = re.compile(r"[’ʼ`´‘']")
_NON_WORD = re.compile(r"[^\w\sʼ-]", re.UNICODE)
_SPACES = re.compile(r"\s+")
# Common Russian letters typed instead of Ukrainian ones.
_LETTER_MAP = str.maketrans({"ё": "е", "ы": "и", "э": "е", "ъ": "ʼ"})

# Ukrainian inflection endings, longest first.
_SUFFIXES = sorted(
    ["ями", "ами", "ові", "еві", "ів", "їв", "ей", "ям", "ам", "ах", "ях", "ою", "ею", "єю",
     "ом", "ем", "єм",
     "ий", "ій", "ої", "ого", "ому", "і", "и", "ї", "а", "я", "у", "ю", "е", "о", "ь"],
    key=len,
    reverse=True,
)
_MIN_STEM = 3


def normalize_name(text: str) -> str:
    text = (text or "").strip().lower().translate(_LETTER_MAP)
    text = _APOSTROPHES.sub("ʼ", text)
    text = _NON_WORD.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def stem_word(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= _MIN_STEM:
            return word[: -len(suffix)]
    return word


def stem_phrase(text: str) -> str:
    return " ".join(stem_word(w) for w in normalize_name(text).split())


@dataclass
class IngredientIndex:
    """In-memory lookup index; the catalog is small so we build it per request."""

    exact: dict[str, int] = field(default_factory=dict)
    stems: dict[str, int | None] = field(default_factory=dict)  # None = ambiguous
    names: dict[int, str] = field(default_factory=dict)
    max_words: int = 1

    def add(self, ingredient_id: int, text: str) -> None:
        norm = normalize_name(text)
        if not norm:
            return
        self.exact.setdefault(norm, ingredient_id)
        stem = stem_phrase(norm)
        existing = self.stems.get(stem, ingredient_id)
        self.stems[stem] = ingredient_id if existing == ingredient_id else None
        self.max_words = max(self.max_words, len(norm.split()))

    def resolve(self, text: str) -> int | None:
        norm = normalize_name(text)
        if not norm:
            return None
        if norm in self.exact:
            return self.exact[norm]
        return self.stems.get(stem_phrase(norm))

    def find_in_text(self, text: str) -> list[tuple[int, str]]:
        """Find ingredient mentions in free text (longest n-gram first)."""
        words = normalize_name(text).split()
        found: list[tuple[int, str]] = []
        used = [False] * len(words)
        for n in range(min(self.max_words, 4), 0, -1):
            for i in range(len(words) - n + 1):
                if any(used[i : i + n]):
                    continue
                phrase = " ".join(words[i : i + n])
                ing_id = self.resolve(phrase)
                if ing_id is not None:
                    found.append((ing_id, phrase))
                    for k in range(i, i + n):
                        used[k] = True
        return found


def build_index() -> IngredientIndex:
    from .models import Ingredient, IngredientAlias

    index = IngredientIndex()
    for ing_id, name in Ingredient.objects.values_list("id", "name"):
        index.add(ing_id, name)
        index.names[ing_id] = name
    for ing_id, alias in IngredientAlias.objects.values_list("ingredient_id", "alias"):
        index.add(ing_id, alias)
    return index


def resolve_ingredient(text: str, index: IngredientIndex | None = None):
    from .models import Ingredient

    index = index or build_index()
    ing_id = index.resolve(text)
    return Ingredient.objects.filter(id=ing_id).first() if ing_id else None
