import pytest

from apps.catalog.dietary import DietProfile, IngredientFacts, RestrictionRule, evaluate, facts_for_ingredient, profile_for_user, rule_from_model
from apps.catalog.models import DietaryRestriction, Recipe

from .conftest import ing, set_restrictions

pytestmark = pytest.mark.django_db


def rule(code):
    return rule_from_model(DietaryRestriction.objects.get(code=code))


def facts(*names):
    return [facts_for_ingredient(ing(n)) for n in names]


def test_vegetarian_excludes_meat_and_fish_but_allows_eggs():
    p = DietProfile(rules=[rule("vegetarian")])
    assert evaluate(facts("Куряче філе", "Рис"), p).status == "incompatible"
    assert evaluate(facts("Лосось"), p).status == "incompatible"
    assert evaluate(facts("Яйця", "Помідор"), p).status == "compatible"


def test_vegan_excludes_eggs_dairy_and_honey():
    p = DietProfile(rules=[rule("vegan")])
    for name in ("Яйця", "Молоко", "Мед", "Вершкове масло"):
        assert evaluate(facts(name), p).status == "incompatible", name
    assert evaluate(facts("Тофу", "Рис", "Морква"), p).status == "compatible"


def test_lactose_free():
    p = DietProfile(rules=[rule("lactose_free")])
    assert evaluate(facts("Молоко"), p).status == "incompatible"
    assert evaluate(facts("Оливкова олія", "Помідор"), p).status == "compatible"


def test_gluten_free_may_contain_is_unverified_not_safe():
    p = DietProfile(rules=[rule("gluten_free")])
    assert evaluate(facts("Борошно пшеничне"), p).status == "incompatible"
    v = evaluate(facts("Гречка"), p)  # may contain traces
    assert v.status == "unverified"
    assert not v.as_dict()["is_safe_for_allergies"]


def test_nut_allergy_blocks_walnuts():
    p = DietProfile(rules=[rule("nut_allergy")])
    v = evaluate(facts("Волоські горіхи", "Буряк"), p)
    assert v.status == "incompatible" and v.blocks_recommendation
    assert any(i.is_allergy for i in v.violations)


def test_egg_and_dairy_allergy():
    assert evaluate(facts("Майонез"), DietProfile(rules=[rule("egg_allergy")])).status == "incompatible"
    assert evaluate(facts("Сметана"), DietProfile(rules=[rule("dairy_allergy")])).status == "incompatible"


def test_incomplete_allergen_data_is_unverified_and_blocks_allergy_users():
    v = evaluate(facts("Хліб"), DietProfile(rules=[rule("sesame_allergy")]))
    assert v.status == "unverified"
    assert v.blocks_recommendation  # allergy-relevant uncertainty is a hard stop
    # For a non-allergy restriction the same uncertainty is shown but not blocking
    v2 = evaluate(facts("Соєвий соус"), DietProfile(rules=[rule("lactose_free")]))
    assert v2.status == "unverified" and not v2.blocks_recommendation


def test_unknown_ingredient_is_unverified_and_blocks_for_allergies():
    unknown = [IngredientFacts(name="соус чилі-манго")]
    allergic = DietProfile(rules=[rule("nut_allergy")])
    v = evaluate(unknown, allergic)
    assert v.status == "unverified" and v.blocks_recommendation
    v2 = evaluate(unknown, DietProfile(rules=[rule("vegetarian")]))
    assert v2.status == "unverified" and not v2.blocks_recommendation


def test_explicit_exclusions():
    tomato = ing("Помідор")
    p = DietProfile(excluded_ingredients={tomato.id: "allergy"})
    v = evaluate(facts("Помідор"), p)
    assert v.status == "incompatible" and v.violations[0].is_allergy


def test_no_restrictions_status():
    assert evaluate(facts("Рис"), DietProfile()).status == "no_restrictions"


def test_safety_is_not_inferred_from_title():
    """A recipe called 'vegan' that contains milk is still incompatible: only ingredients matter."""
    r = Recipe.objects.create(name="Веганські млинці без молока", slug="fake-vegan", prep_time=5, cook_time=5,
                              category="breakfast", is_verified=True)
    r.ingredients.create(ingredient=ing("Молоко"), quantity=200, unit="ml")
    p = DietProfile(rules=[rule("vegan")])
    assert evaluate([facts_for_ingredient(ri.ingredient) for ri in r.ingredients.all()], p).status == "incompatible"


def test_profile_for_user(user):
    set_restrictions(user, "vegan", "nut_allergy")
    p = profile_for_user(user)
    assert {r.code for r in p.rules} == {"vegan", "nut_allergy"}
    assert p.has_allergies


def test_restrictions_api(client):
    all_r = client.get("/api/restrictions/")
    assert all_r.status_code == 200 and len(all_r.data) >= 7
    kinds = {r["code"]: r["kind"] for r in all_r.data}
    assert kinds["nut_allergy"] == "allergy" and kinds["vegetarian"] == "diet"
    r = client.put("/api/users/restrictions/", {"codes": ["vegetarian", "egg_allergy"]}, format="json")
    assert r.status_code == 200 and {x["code"] for x in r.data} == {"vegetarian", "egg_allergy"}
    r = client.put("/api/users/restrictions/", {"codes": ["vegetarian"]}, format="json")
    assert [x["code"] for x in r.data] == ["vegetarian"]
    bad = client.put("/api/users/restrictions/", {"codes": ["paleo"]}, format="json")
    assert bad.status_code == 400


def test_exclusions_api(client):
    tomato = ing("Помідор")
    r = client.post("/api/users/exclusions/", {"ingredient_id": tomato.id, "reason": "allergy"}, format="json")
    assert r.status_code == 201
    assert client.post("/api/users/exclusions/", {"ingredient_id": tomato.id}, format="json").status_code == 400
    lst = client.get("/api/users/exclusions/")
    assert lst.data[0]["ingredient"]["name"] == "Помідор"
    # Recipes with tomatoes are now flagged as incompatible
    shakshuka = Recipe.objects.get(slug="shakshuka")
    detail = client.get(f"/api/recipes/{shakshuka.id}/")
    assert detail.data["diet"]["status"] == "incompatible"
