import pytest

from apps.catalog.normalization import IngredientIndex, build_index, normalize_name, resolve_ingredient, stem_word

pytestmark = pytest.mark.django_db


def test_normalize_name_handles_case_apostrophes_and_spaces():
    assert normalize_name("  М'ЯСО  ") == "мʼясо"
    assert normalize_name("м’ясо") == "мʼясо"
    assert normalize_name("Сіль,   кам'яна!") == "сіль камʼяна"


@pytest.mark.parametrize("text", ["помідор", "помідори", "Томат", "томати", "помідорів"])
def test_tomato_synonyms_resolve_to_same_ingredient(text):
    assert resolve_ingredient(text).name == "Помідор"


@pytest.mark.parametrize("text,expected", [
    ("курка", "Куряче філе"), ("курку", "Куряче філе"), ("яйце", "Яйця"), ("яєць", "Яйця"),
    ("моркву", "Морква"), ("цибулю", "Цибуля"), ("творог", "Кисломолочний сир"), ("олія", "Соняшникова олія"),
    ("картоплі", "Картопля"), ("гриби", "Печериці"),
])
def test_inflected_forms(text, expected):
    assert resolve_ingredient(text).name == expected


def test_unknown_ingredient_returns_none():
    assert resolve_ingredient("драконячий фрукт") is None
    assert resolve_ingredient("") is None


def test_find_ingredients_in_sentence():
    index = build_index()
    found = {index.names[i] for i, _ in index.find_in_text("У мене є курка, рис, морква та яйця.")}
    assert found == {"Куряче філе", "Рис", "Морква", "Яйця"}


def test_multiword_match_takes_precedence():
    index = build_index()
    found = [index.names[i] for i, _ in index.find_in_text("маю оливкову олію і чорний перець")]
    assert "Оливкова олія" in found and "Чорний перець мелений" in found
    assert "Соняшникова олія" not in found and "Болгарський перець" not in found


def test_ambiguous_stem_resolves_to_nothing():
    index = IngredientIndex()
    index.add(1, "сира")
    index.add(2, "сиру")  # same stem "сир" for different ingredients
    assert index.resolve("сирі") is None
    assert index.resolve("сира") == 1  # exact still works


def test_stem_word_keeps_short_words():
    assert stem_word("рис") == "рис"
    assert stem_word("помідори") == "помідор"
