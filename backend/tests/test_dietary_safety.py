"""Deterministic dietary-safety tests across the whole recommendation pipeline.

Allergies are strict ELIGIBILITY constraints: a recipe that violates one (or cannot be verified for
one) is never returned, regardless of how well it matches the request or what an LLM says.
"""
import pytest

from apps.catalog.dietary import STATUS_LABELS, DietProfile, IngredientFacts, evaluate, facts_for_ingredient, rule_from_model
from apps.catalog.models import DietaryRestriction
from apps.catalog.normalization import build_index
from apps.recommendations.llm.base import LLMNotConfigured
from apps.recommendations.pipeline import RecommendationService

from .conftest import EMPTY_PARSE, FakeProvider, ing, set_restrictions

pytestmark = pytest.mark.django_db


def nc():
    raise LLMNotConfigured("no key")


def recommend(user, query, provider_factory=nc, **kw):
    return RecommendationService(user, provider_factory=provider_factory).recommend(query, **kw)


def all_ingredient_names(res):
    return {i["name"] for r in res["results"] for i in r["ingredients"]}


def rule(code):
    return rule_from_model(DietaryRestriction.objects.get(code=code))


# ---------------------------------------------------------------- labels
def test_status_labels_are_unambiguous():
    assert STATUS_LABELS["no_restrictions"] == "Обмеження не вказані"
    assert "Без обмежень" not in STATUS_LABELS.values()
    assert len(set(STATUS_LABELS.values())) == 4


# ---------------------------------------------------------------- milk
def test_milk_allergy_blocks_cheese_requested_by_alias(user):
    set_restrictions(user, "dairy_allergy")
    res = recommend(user, "паста з куркою і пармезаном")
    names = all_ingredient_names(res)
    assert not names & {"Твердий сир", "Вершки", "Молоко", "Вершкове масло", "Сметана"}
    assert all(r["diet"]["status"] == "compatible" for r in res["results"])
    assert any("Паста з куркою та сиром" == e["name"] for e in res["excluded"]["examples"]) or res["excluded"]["count"] > 0


def test_milk_allergy_alias_resolution():
    idx = build_index()
    cheese = ing("Твердий сир")
    for alias in ("сиром", "пармезан", "моцарела", "сиру"):
        assert idx.resolve(alias) == cheese.id, alias
    v = evaluate([facts_for_ingredient(cheese)], DietProfile(rules=[rule("dairy_allergy")]))
    assert v.status == "incompatible" and v.blocks_recommendation


# ---------------------------------------------------------------- eggs
def test_egg_allergy_blocks_may_contain_and_compound_ingredients(user):
    set_restrictions(user, "egg_allergy")
    # pasta "may contain" eggs → uncertain for an allergy → blocked; mayonnaise contains eggs
    v_pasta = evaluate([facts_for_ingredient(ing("Макарони"))], DietProfile(rules=[rule("egg_allergy")]))
    assert v_pasta.status == "unverified" and v_pasta.blocks_recommendation
    res = recommend(user, "курка макарони і сир")
    names = all_ingredient_names(res)
    assert "Яйця" not in names and "Майонез" not in names and "Макарони" not in names


# ---------------------------------------------------------------- nuts
def test_nut_allergy_excludes_walnut_salad_even_when_requested(user):
    set_restrictions(user, "nut_allergy")
    res = recommend(user, "салат з буряка з горіхами")
    assert "Салат з буряка з горіхами та часником" not in [r["name"] for r in res["results"]]
    assert "Волоські горіхи" not in all_ingredient_names(res)


# ---------------------------------------------------------------- gluten
def test_gluten_free_excludes_wheat_and_pasta(user):
    set_restrictions(user, "gluten_free")
    res = recommend(user, "макарони з сиром")
    names = all_ingredient_names(res)
    assert "Макарони" not in names and "Борошно пшеничне" not in names and "Хліб" not in names
    # intolerance (not allergy): may-contain items are shown but labelled as not fully verifiable
    for r in res["results"]:
        if "Гречка" in {i["name"] for i in r["ingredients"]}:
            assert r["diet"]["status"] == "unverified"


# ---------------------------------------------------------------- vegan
def test_vegan_excludes_all_animal_products(user):
    set_restrictions(user, "vegan")
    res = recommend(user, "щось ситне на вечерю")
    animal = {"Куряче філе", "Яйця", "Молоко", "Твердий сир", "Мед", "Вершкове масло", "Сметана", "Лосось", "Хек", "Креветки", "Майонез"}
    assert not all_ingredient_names(res) & animal
    assert res["results"], "vegan users should still get suggestions"


# ---------------------------------------------------------------- multiple
def test_multiple_simultaneous_restrictions(user):
    set_restrictions(user, "vegan", "gluten_free", "nut_allergy")
    res = recommend(user, "")
    names = all_ingredient_names(res)
    assert not names & {"Волоські горіхи", "Борошно пшеничне", "Макарони", "Хліб", "Яйця", "Молоко"}
    for r in res["results"]:
        assert r["diet"]["status"] in ("compatible", "unverified")
        # nut ALLERGY: anything unverified must not be an allergy-relevant uncertainty
        assert not any(i["is_allergy"] for i in r["diet"]["issues"])


# ---------------------------------------------------------------- unknown ingredients
def test_unknown_ingredient_cannot_be_called_safe():
    p = DietProfile(rules=[rule("dairy_allergy")])
    v = evaluate([IngredientFacts(name="Соус песто")], p)
    assert v.status == "unverified" and v.blocks_recommendation
    assert not v.as_dict()["is_safe_for_allergies"]


def test_generated_recipe_with_unknown_ingredient_rejected_for_allergy_user(user):
    set_restrictions(user, "nut_allergy")
    provider = FakeProvider({
        "parse": [EMPTY_PARSE],
        "rank": [{"ranked": [], "summary": "Ця страва безпечна для алергіків.", "generated": [{
            "name": "Паста з песто", "description": "", "servings": 2, "total_time_minutes": 20,
            "difficulty": "easy", "category": "main",
            "ingredients": [{"name": "макарони", "quantity": 200, "unit": "g"},
                            {"name": "соус песто", "quantity": 60, "unit": "g"}],
            "steps": ["Відваріть макарони.", "Змішайте з песто."],
            "reason": "Гіпоалергенна і безпечна страва."}]}],
    })
    res = recommend(user, "паста", provider_factory=lambda: provider)
    assert all(r["source"] != "generated" for r in res["results"])
    assert any("Паста з песто" in w for w in res["warnings"])
    # the LLM's safety claim is stripped, never shown
    assert not (res["summary"] or "").lower().count("безпечн")


def test_generated_recipe_violating_restriction_rejected(user):
    set_restrictions(user, "dairy_allergy")
    provider = FakeProvider({
        "parse": [EMPTY_PARSE],
        "rank": [{"ranked": [], "summary": None, "generated": [{
            "name": "Курка під сиром", "description": "", "servings": 2, "total_time_minutes": 25,
            "difficulty": "easy", "category": "main",
            "ingredients": [{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "сир", "quantity": 80, "unit": "g"}],
            "steps": ["Запечіть курку під сиром."], "reason": "Ситно."}]}],
    })
    res = recommend(user, "курка", provider_factory=lambda: provider)
    assert all(r["source"] != "generated" for r in res["results"])


def test_allergy_is_not_a_score_component(user):
    set_restrictions(user, "dairy_allergy")
    res = recommend(user, "курка")
    for r in res["results"]:
        assert {c["key"] for c in r["score"]["components"]} == {"relevance", "availability", "time", "history", "freshness"}


def test_no_restrictions_label_in_results(user):
    res = recommend(user, "курка")
    assert {r["diet"]["status"] for r in res["results"]} <= {"no_restrictions", "unverified"}
    for r in res["results"]:
        if r["diet"]["status"] == "no_restrictions":
            assert r["diet"]["label"] == "Обмеження не вказані"
            assert r["diet"]["is_safe_for_allergies"] is False
