"""Labelled Ukrainian query dataset for the intent classifier.

Two sources:

1. ``data/intent_handwritten.jsonl`` — queries written and labelled by hand (realistic phrasing,
   idioms, paraphrases the rule-based parser does not know: «щось на ранок», «рослинне», «пісне»,
   «на скору руку», «щоб наїстися»…).
2. Programmatic augmentation (``augment``): a seeded template grammar that combines paraphrase
   lexicons for every label with openers, neutral ingredient fillers, «без <інгредієнт>» distractors
   (which must NOT be read as a diet), time / servings phrases, and noise (typos, casing, apostrophes).

Every example has the same schema::

    {"text": str, "categories": [..], "diets": [..], "prefs": [..], "time": int|None, "servings": int|None}
"""
from __future__ import annotations

import json
import random
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
HANDWRITTEN_PATH = DATA_DIR / "intent_handwritten.jsonl"

CATEGORIES = ["breakfast", "main", "soup", "salad", "side", "snack", "dessert"]
DIETS = ["no_dairy", "lactose_free", "gluten_free", "vegan", "vegetarian", "no_eggs", "no_nuts", "no_fish", "no_seafood", "no_soy"]
PREFS = ["ситне", "легке", "швидко", "просто", "корисне", "гостре", "солодке"]
GROUPS = {"categories": CATEGORIES, "diets": DIETS, "prefs": PREFS}

CATEGORY_PHRASES = {
    "breakfast": ["на сніданок", "сніданок", "щось на ранок", "зранку", "ранкова страва", "на сніданочок",
                  "до ранкової кави", "на ранок", "щоб поснідати"],
    "main": ["на вечерю", "вечеря", "основна страва", "на друге", "щось на вечір", "увечері", "гаряча страва",
             "на ланч", "повноцінна страва", "щоб повечеряти"],
    "soup": ["суп", "супчик", "перша страва", "на перше", "юшка", "бульйон", "крем-суп", "борщ", "щось рідке"],
    "salad": ["салат", "салатик", "овочевий салат", "свіжий салат", "щось із сирих овочів"],
    "side": ["гарнір", "гарнірчик", "до мʼяса гарнір", "що подати до риби", "гарнір до котлет", "щось до курки на гарнір"],
    "snack": ["перекус", "закуска", "щось перекусити", "до пива", "закуска на свято", "снек", "на перекус",
              "щось до вина", "закусочка"],
    "dessert": ["десерт", "до чаю", "випічка", "щось до чаю", "пиріг", "на десерт", "печиво", "щось спекти"],
    # «обід» is ambiguous in Ukrainian: soup or a main dish (same convention as the rule parser)
    "lunch": ["на обід", "обід", "щоб пообідати", "обідня страва"],
}
CATEGORY_LABELS = {"lunch": ["soup", "main"]}

DIET_PHRASES = {
    "no_dairy": ["без молочних", "без молочних продуктів", "без молока", "без молочки", "молочне мені не можна",
                 "нічого молочного", "без сиру і вершків", "алергія на молоко", "без молока та сметани"],
    "lactose_free": ["без лактози", "безлактозне", "непереносимість лактози", "лактоза мені шкодить", "не переношу лактозу"],
    "gluten_free": ["без глютену", "безглютенове", "у мене целіакія", "глютен не можна", "без пшеничного борошна",
                    "не переношу глютен", "без клейковини"],
    "vegan": ["веганське", "для вегана", "рослинне", "без тваринних продуктів", "пісне", "без продуктів тваринного походження",
              "я веган", "веганська страва", "на рослинній основі"],
    "vegetarian": ["вегетаріанське", "без мʼяса", "не їм мʼяса", "для вегетаріанця", "вегетаріанська страва", "без мяса",
                   "мʼясо не їм", "щось безмʼясне"],
    "no_eggs": ["без яєць", "без яйця", "алергія на яйця", "яйця не можна", "яйця не їм"],
    "no_nuts": ["без горіхів", "алергія на горіхи", "без арахісу", "без горішків", "горіхи не можна"],
    "no_fish": ["без риби", "рибу не їм", "алергія на рибу", "нічого рибного"],
    "no_seafood": ["без морепродуктів", "без креветок", "алергія на морепродукти", "морепродукти не можна"],
    "no_soy": ["без сої", "без соєвого соусу", "алергія на сою", "нічого соєвого"],
}
PREF_PHRASES = {
    "ситне": ["ситне", "щось ситне", "поживне", "щоб наїстися", "ситненьке", "щоб надовго вистачило", "калорійне"],
    "легке": ["легке", "щось легке", "не важке", "легеньке", "низькокалорійне", "дієтичне"],
    "швидко": ["швидко", "на скору руку", "нашвидкуруч", "швиденько", "швидке", "поки є кілька хвилин"],
    "просто": ["просте", "нескладне", "для початківця", "простенько", "без складних кроків"],
    "корисне": ["корисне", "здорове", "для здоровʼя", "корисненьке", "правильне харчування", "для схуднення"],
    "гостре": ["гостре", "пікантне", "гостреньке", "з перчинкою"],
    "солодке": ["солодке", "солоденьке", "щось солодке", "смаколик"],
}
OPENERS = ["", "", "хочу", "порадь", "що приготувати", "підкажи", "мені потрібно", "шукаю", "що можна зробити",
           "допоможи вибрати", "є ідея", "що зварити"]
VEG_FILLERS = ["з картоплею", "з гречки", "з того, що є", "з овочами", "з рисом", "з грибами", "з помідорами",
               "є кабачок і морква", "з сочевиці", "з гарбуза"]
MEAT_FILLERS = ["з куркою", "курка і сир", "з яловичиною", "у мене є курка", "зі свининою"]
# «без X» where X is an ingredient, not a diet: the classifier must not turn these into diet labels
NEUTRAL_EXCLUSIONS = ["без цибулі", "без часнику", "без грибів", "без капусти", "без буряка", "без перцю", "без моркви"]
TIME_TEMPLATES = ["до {n} хвилин", "за {n} хв", "хвилин за {n}", "не довше {n} хв", "до {n} хв", "за {n} хвилин"]
TIME_FIXED = [("за пів години", 30), ("до години", 60), ("за годину", 60), ("за півтори години", 90),
              ("за двадцять хвилин", 20), ("за десять хвилин", 10), ("за півгодини", 30)]
TIME_VALUES = [10, 15, 20, 25, 30, 35, 40, 45, 50, 60]
SERVING_FIXED = [("на двох", 2), ("на трьох", 3), ("на чотирьох", 4), ("на одного", 1), ("удвох", 2),
                 ("нас шестеро", 6), ("на пʼятьох", 5)]
SERVING_TEMPLATES = ["на {n} порції", "на {n} порцій", "для {n} осіб", "нас буде {n}", "на {n} людей"]
SEPARATORS = [" ", ", ", " і ", ". ", " — "]
PLANT_DIETS = {"vegan", "vegetarian"}


def load_handwritten(path: Path = HANDWRITTEN_PATH) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(_validate(json.loads(line)))
    return rows


def _validate(row: dict) -> dict:
    for group, allowed in GROUPS.items():
        bad = set(row.get(group, [])) - set(allowed)
        if bad:
            raise ValueError(f"unknown {group} labels {bad} in {row['text']!r}")
    return {"text": row["text"], "categories": list(row.get("categories", [])), "diets": list(row.get("diets", [])),
            "prefs": list(row.get("prefs", [])), "time": row.get("time"), "servings": row.get("servings"),
            "source": row.get("source", "handwritten")}


def _typo(word: str, rng: random.Random) -> str:
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 1)
    op = rng.choice(["drop", "swap", "dup"])
    if op == "drop":
        return word[:i] + word[i + 1:]
    if op == "swap":
        return word[:i - 1] + word[i] + word[i - 1] + word[i + 1:]
    return word[:i] + word[i] + word[i:]


def _noise(text: str, rng: random.Random) -> str:
    if rng.random() < 0.15:
        words = text.split()
        k = rng.randrange(len(words))
        words[k] = _typo(words[k], rng)
        text = " ".join(words)
    if rng.random() < 0.15:
        text = text.replace("ʼ", rng.choice(["'", "’", ""]))
    if rng.random() < 0.35:
        text = text[:1].upper() + text[1:]
    return text


def augment(n: int = 2400, seed: int = 42) -> list[dict]:
    """Generate ``n`` labelled queries from the template grammar (deterministic for a given seed)."""
    rng = random.Random(seed)
    rows: list[dict] = []
    seen: set[str] = set()
    attempts = 0
    while len(rows) < n and attempts < n * 20:
        attempts += 1
        parts: list[str] = []
        cats: list[str] = []
        diets: list[str] = []
        prefs: list[str] = []
        time = servings = None

        if rng.random() < 0.7:
            key = rng.choice(list(CATEGORY_PHRASES))
            parts.append(rng.choice(CATEGORY_PHRASES[key]))
            cats = CATEGORY_LABELS.get(key, [key])
        for code in rng.sample(DIETS, k=rng.choices([0, 1, 2], weights=[0.45, 0.4, 0.15])[0]):
            if code in PLANT_DIETS and PLANT_DIETS & set(diets):
                continue
            parts.append(rng.choice(DIET_PHRASES[code]))
            diets.append(code)
        for pref in rng.sample(PREFS, k=rng.choices([0, 1, 2], weights=[0.5, 0.4, 0.1])[0]):
            parts.append(rng.choice(PREF_PHRASES[pref]))
            prefs.append(pref)
        if rng.random() < 0.35:
            if rng.random() < 0.3:
                phrase, time = rng.choice(TIME_FIXED)
            else:
                time = rng.choice(TIME_VALUES)
                phrase = rng.choice(TIME_TEMPLATES).format(n=time)
            parts.append(phrase)
        if rng.random() < 0.25:
            if rng.random() < 0.5:
                phrase, servings = rng.choice(SERVING_FIXED)
            else:
                servings = rng.randint(2, 8)
                phrase = rng.choice(SERVING_TEMPLATES).format(n=servings)
            parts.append(phrase)
        if rng.random() < 0.3:
            fillers = VEG_FILLERS if PLANT_DIETS & set(diets) else VEG_FILLERS + MEAT_FILLERS
            parts.append(rng.choice(fillers))
        if rng.random() < 0.15:
            parts.append(rng.choice(NEUTRAL_EXCLUSIONS))
        if not (cats or diets or prefs or time or servings):
            continue

        rng.shuffle(parts)
        opener = rng.choice(OPENERS)
        text = parts[0]
        for p in parts[1:]:
            text += rng.choice(SEPARATORS) + p
        if opener:
            text = f"{opener} {text}"
        text = _noise(text, rng)
        if text.lower() in seen:
            continue
        seen.add(text.lower())
        rows.append({"text": text, "categories": cats, "diets": diets, "prefs": prefs, "time": time,
                     "servings": servings, "source": "augmented"})
    return rows


def split(rows: list[dict], test_size: float, seed: int) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    idx = list(range(len(rows)))
    rng.shuffle(idx)
    cut = int(round(len(rows) * (1 - test_size)))
    return [rows[i] for i in idx[:cut]], [rows[i] for i in idx[cut:]]


def build_splits(seed: int = 42, n_augmented: int = 2400) -> dict[str, list[dict]]:
    """train = 80% augmented + 50% hand-written; two test sets are reported separately:
    ``test_augmented`` (held-out 20% of the grammar) and ``test_handwritten`` (unseen human phrasing)."""
    hand = load_handwritten()
    aug = augment(n_augmented, seed)
    aug_train, aug_test = split(aug, 0.2, seed)
    hand_train, hand_test = split(hand, 0.5, seed + 1)
    return {"train": aug_train + hand_train, "test_augmented": aug_test, "test_handwritten": hand_test}


def write_jsonl(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
