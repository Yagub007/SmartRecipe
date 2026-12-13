"""Rule-based parser for Ukrainian natural-language requests.

Always runs (also without an LLM). When an LLM is available its structured parse is
merged in by ``merge_constraints`` — restrictions are combined with a union so that
neither parser can *remove* a safety constraint the other one found.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from apps.catalog.normalization import IngredientIndex, normalize_name

CATEGORY_WORDS = {
    "сніданок": ["breakfast"], "сніданку": ["breakfast"], "зранку": ["breakfast"],
    "обід": ["soup", "main"], "обіду": ["soup", "main"],
    "вечеря": ["main"], "вечерю": ["main"], "вечері": ["main"], "ввечері": ["main"],
    "суп": ["soup"], "супу": ["soup"], "борщ": ["soup"],
    "салат": ["salad"], "салату": ["salad"],
    "десерт": ["dessert"], "солодке": ["dessert"], "солодкого": ["dessert"], "випічка": ["dessert"],
    "перекус": ["snack"], "закуска": ["snack"], "закуску": ["snack"],
    "гарнір": ["side"], "гарніру": ["side"],
}
VALID_CATEGORIES = {"breakfast", "main", "soup", "salad", "side", "snack", "dessert"}

# phrase (normalised prefix) -> (restriction code it implies, human label)
DIET_PATTERNS = [
    (r"без молочн|без молока|без сиру|без вершк", "no_dairy", "Без молочних продуктів"),
    (r"без лактоз", "lactose_free", "Без лактози"),
    (r"без глютен|безглютен", "gluten_free", "Без глютену"),
    (r"веган", "vegan", "Веганське"),
    (r"вегетаріан|без мʼяса|без м'яса|без мяса", "vegetarian", "Вегетаріанське"),
    (r"без яєць|без яйц", "no_eggs", "Без яєць"),
    (r"без горіх", "no_nuts", "Без горіхів"),
    (r"без риби", "no_fish", "Без риби"),
    (r"без морепродукт|без креветок", "no_seafood", "Без морепродуктів"),
    (r"без сої|без соєв", "no_soy", "Без сої"),
]

# Query-level restriction codes → (forbidden allergens, forbidden origins)
QUERY_RESTRICTIONS = {
    "no_dairy": (["milk", "lactose"], ["dairy"]),
    "lactose_free": (["lactose"], []),
    "gluten_free": (["gluten"], []),
    "vegan": ([], ["meat", "fish", "seafood", "dairy", "egg", "honey", "other"]),
    "vegetarian": ([], ["meat", "fish", "seafood"]),
    "no_eggs": (["eggs"], ["egg"]),
    "no_nuts": (["tree_nuts", "peanuts"], []),
    "no_fish": (["fish"], ["fish"]),
    "no_seafood": (["crustaceans"], ["seafood"]),
    "no_soy": (["soy"], []),
}
QUERY_RESTRICTION_LABELS = {code: label for _, code, label in DIET_PATTERNS}

PREFERENCE_WORDS = {
    "ситн": "ситне", "поживн": "ситне", "легк": "легке", "швидк": "швидко", "прост": "просто",
    "корисн": "корисне", "здоров": "корисне", "гостр": "гостре", "солодк": "солодке",
}


# Phrases that mean "I have these ingredients". Without one of them, ingredients named in the
# request are treated as WISHES, never as proof that the user owns them.
AVAILABILITY_RE = re.compile(
    r"(?:\b(?:у|в)\s+мене\s+(?:є|залиш\w*|лиш\w*)|\bмаю\b|\bвдома\s+є\b|\bє\s+вдома\b|"
    r"\bв\s+холодильнику\b|\bзалишил\w*|\bлишил\w*|\bз\s+того\s*,?\s+що\s+є\b)"
)


@dataclass
class ParsedQuery:
    max_time: int | None = None
    categories: list[str] = field(default_factory=list)
    include_ingredient_ids: list[int] = field(default_factory=list)
    # subset of include_ingredient_ids the user explicitly said they have ("у мене є курка")
    declared_available_ids: list[int] = field(default_factory=list)
    exclude_ingredient_ids: list[int] = field(default_factory=list)
    restriction_codes: list[str] = field(default_factory=list)
    preferences: list[str] = field(default_factory=list)
    servings: int | None = None
    unresolved_ingredients: list[str] = field(default_factory=list)
    source: str = "rules"

    def as_dict(self) -> dict:
        return asdict(self)


_TIME_RE = re.compile(r"(\d{1,3})\s*(хв|хвилин|min)")
_HOUR_RE = re.compile(r"(\d{1,2}(?:[.,]\d)?)\s*(год|годин)")
_SERVINGS_RE = re.compile(r"на\s+(\d{1,2})\s*(ос|порц|люд|персон)")
_EXCLUDE_RE = re.compile(r"\bбез\s+([\wʼ'-]+(?:\s+[\wʼ'-]+)?)")


def parse_query(text: str, index: IngredientIndex) -> ParsedQuery:
    q = ParsedQuery()
    raw = normalize_name(text)
    if not raw:
        return q

    m = _TIME_RE.search(raw)
    if m:
        q.max_time = int(m.group(1))
    else:
        h = _HOUR_RE.search(raw)
        if h:
            q.max_time = int(float(h.group(1).replace(",", ".")) * 60)
        elif "півгодини" in raw or "пів години" in raw:
            q.max_time = 30
        elif re.search(r"\bгодин[уа]\b", raw):
            q.max_time = 60

    for word in raw.split():
        for cat in CATEGORY_WORDS.get(word, []):
            if cat not in q.categories:
                q.categories.append(cat)

    lowered = (text or "").lower().replace("’", "ʼ")
    for pattern, code, _ in DIET_PATTERNS:
        if re.search(pattern, lowered) and code not in q.restriction_codes:
            q.restriction_codes.append(code)

    for stem, pref in PREFERENCE_WORDS.items():
        if re.search(rf"\b{stem}", raw) and pref not in q.preferences:
            q.preferences.append(pref)
    if "швидко" in q.preferences and q.max_time is None:
        q.max_time = 30

    s = _SERVINGS_RE.search(raw)
    if s:
        q.servings = int(s.group(1))

    # "без X" exclusions (only when X is an ingredient, not a diet phrase already handled)
    excluded_spans: list[str] = []
    for m in _EXCLUDE_RE.finditer(raw):
        phrase = m.group(1)
        for candidate in (phrase, phrase.split()[0]):
            ing_id = index.resolve(candidate)
            if ing_id:
                if ing_id not in q.exclude_ingredient_ids:
                    q.exclude_ingredient_ids.append(ing_id)
                excluded_spans.append(candidate)
                break

    without_exclusions = raw
    for span in excluded_spans:
        without_exclusions = without_exclusions.replace(f"без {span}", " ")
    for ing_id, _phrase in index.find_in_text(without_exclusions):
        if ing_id not in q.include_ingredient_ids and ing_id not in q.exclude_ingredient_ids:
            q.include_ingredient_ids.append(ing_id)

    # Availability is only claimed for ingredients that appear AFTER an availability phrase
    # in the same sentence ("Хочу пасту. У мене є курка і сир" → only курка, сир).
    for sentence in re.split(r"[.!?;\n]+", (text or "").lower().replace("’", "ʼ")):
        m = AVAILABILITY_RE.search(sentence)
        if not m:
            continue
        tail = sentence[m.end():]
        for span in excluded_spans:
            tail = tail.replace(f"без {span}", " ")
        for ing_id, _phrase in index.find_in_text(tail):
            if ing_id in q.include_ingredient_ids and ing_id not in q.declared_available_ids:
                q.declared_available_ids.append(ing_id)
    return q


def merge_constraints(rules: ParsedQuery, llm: ParsedQuery | None) -> ParsedQuery:
    if llm is None:
        return rules
    merged = ParsedQuery(source="rules+llm")
    times = [t for t in (rules.max_time, llm.max_time) if t]
    merged.max_time = min(times) if times else None
    merged.categories = list(dict.fromkeys(rules.categories + [c for c in llm.categories if c in VALID_CATEGORIES]))
    merged.exclude_ingredient_ids = list(dict.fromkeys(rules.exclude_ingredient_ids + llm.exclude_ingredient_ids))
    merged.include_ingredient_ids = [
        i for i in dict.fromkeys(rules.include_ingredient_ids + llm.include_ingredient_ids)
        if i not in merged.exclude_ingredient_ids
    ]
    # Availability claims come only from the deterministic parser (explicit phrases), never from the LLM.
    merged.declared_available_ids = [i for i in rules.declared_available_ids if i in merged.include_ingredient_ids]
    merged.restriction_codes = list(dict.fromkeys(rules.restriction_codes + [c for c in llm.restriction_codes if c in QUERY_RESTRICTIONS]))
    merged.preferences = list(dict.fromkeys(rules.preferences + llm.preferences))[:8]
    merged.servings = rules.servings or llm.servings
    merged.unresolved_ingredients = list(dict.fromkeys(rules.unresolved_ingredients + llm.unresolved_ingredients))
    return merged
