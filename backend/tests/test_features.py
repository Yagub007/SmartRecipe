"""Similar recipes, diet-safe substitutions, weekly meal planner (+ shopping list) and data isolation."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.accounts.models import UserIngredientExclusion
from apps.catalog.dietary import evaluate, facts_for_ingredient, profile_for_user
from apps.catalog.models import Ingredient, Recipe, RecipeIngredient
from apps.pantry.models import ShoppingListItem, UserIngredient
from apps.planner.models import MealPlanEntry

from .conftest import ing, set_restrictions


def rid(slug):
    return Recipe.objects.get(slug=slug).id


def private_recipe(owner, name="Мій секретний суп"):
    r = Recipe.objects.create(name=name, slug=f"private-{owner.id}-{name[:5]}", prep_time=5, cook_time=10, servings=2,
                              category="soup", is_verified=False, owner=owner)
    RecipeIngredient.objects.create(recipe=r, ingredient=ing("Картопля"), quantity=Decimal(2), unit="pcs")
    return r


MONDAY = date(2026, 11, 23)


# ---------------------------------------------------------------- similar recipes
def test_similar_recipes_share_ingredients(client):
    r = client.get(f"/api/recipes/{rid('pasta-z-kurkoiu-i-syrom')}/similar/").json()
    names = [x["name"] for x in r["results"]]
    assert names and "Паста з куркою та сиром" not in names
    assert names[0] == "Макарони з сиром, запечені"
    sims = [x["similarity"] for x in r["results"]]
    assert sims == sorted(sims, reverse=True) and all(0 < s <= 1 for s in sims)
    assert "Макарони" in r["results"][0]["shared_ingredients"]


def test_similar_recipes_respect_restrictions(client, user):
    set_restrictions(user, "vegetarian")
    r = client.get(f"/api/recipes/{rid('pasta-z-kurkoiu-i-syrom')}/similar/?limit=10").json()
    assert r["results"]
    for item in r["results"]:
        assert item["diet"]["status"] != "incompatible"
        recipe = Recipe.objects.get(id=item["id"])
        assert not recipe.ingredients.filter(ingredient__animal_origin__in=["meat", "fish", "seafood"]).exists()


def test_similar_never_leaks_private_recipes(client, other_user):
    secret = private_recipe(other_user)
    assert client.get(f"/api/recipes/{secret.id}/similar/").status_code == 404
    r = client.get(f"/api/recipes/{rid('zapechena-kartoplia-z-chasnykom')}/similar/?limit=12").json()
    assert secret.id not in [x["id"] for x in r["results"]]


# ---------------------------------------------------------------- substitutions
def _all_substitutes(client, slugs):
    out = []
    for slug in slugs:
        for item in client.get(f"/api/recipes/{rid(slug)}/substitutions/").json()["items"]:
            out.extend((item, s) for s in item["substitutes"])
    return out


ALL_SLUGS = ["mlyntsi", "syrnyky", "pasta-z-kurkoiu-i-syrom", "khek-zapechenyi-zi-smetanoiu", "smazhenyi-rys-z-yaitsem",
             "sharlotka", "olivie-z-kurkoiu", "krevetky-z-chasnykom", "kurka-z-rysom-i-ovochamy"]


@pytest.mark.parametrize("codes", [["dairy_allergy"], ["vegan"], ["gluten_free"], ["egg_allergy", "nut_allergy"],
                                   ["lactose_free", "fish_allergy"]])
def test_every_substitute_passes_dietary_check(client, user, codes):
    set_restrictions(user, *codes)
    profile = profile_for_user(user)
    pairs = _all_substitutes(client, ALL_SLUGS)
    assert pairs
    for _, sub in pairs:
        verdict = evaluate([facts_for_ingredient(Ingredient.objects.get(id=sub["ingredient_id"]))], profile)
        assert verdict.status == "compatible", sub


def test_dairy_allergy_flags_milk_and_offers_plant_milk(client, user):
    set_restrictions(user, "dairy_allergy")
    items = client.get(f"/api/recipes/{rid('mlyntsi')}/substitutions/").json()["items"]
    milk = next(i for i in items if i["name"] == "Молоко")
    assert milk["needs_replacement"] and milk["reason"]
    subs = {s["name"] for s in milk["substitutes"]}
    assert "Вівсяне молоко" in subs and "Вершки" not in subs
    assert items[0]["needs_replacement"]  # conflicts first


def test_gluten_free_never_gets_may_contain_substitute(client, user):
    set_restrictions(user, "gluten_free")
    subs = client.get(f"/api/ingredients/{ing('Молоко').id}/substitutes/").json()["substitutes"]
    names = {s["name"] for s in subs}
    assert "Вівсяне молоко" not in names and "Кокосове молоко" in names


def test_excluded_ingredient_is_never_offered(client, user):
    UserIngredientExclusion.objects.create(user=user, ingredient=ing("Тофу"), reason="dislike")
    for _, sub in _all_substitutes(client, ALL_SLUGS):
        assert sub["name"] != "Тофу"


def test_substitutes_already_in_pantry_come_first(client, user):
    UserIngredient.objects.create(user=user, ingredient=ing("Сметана"), quantity=200, unit="g")
    subs = client.get(f"/api/ingredients/{ing('Вершки').id}/substitutes/").json()["substitutes"]
    assert subs[0]["name"] == "Сметана" and subs[0]["in_pantry"]


def test_substitutions_hidden_for_private_recipe_of_other_user(client, other_user):
    assert client.get(f"/api/recipes/{private_recipe(other_user).id}/substitutions/").status_code == 404


# ---------------------------------------------------------------- meal planner
def test_add_entry_and_read_week(client):
    r = client.post("/api/meal-plan/entries/", {"date": "2026-11-25", "meal": "dinner", "recipe_id": rid("deruny"),
                                                 "servings": 3}, format="json")
    assert r.status_code == 201
    week = client.get("/api/meal-plan/?week=2026-11-27").json()
    assert week["week_start"] == "2026-11-23" and week["week_end"] == "2026-11-29"
    wednesday = week["days"][2]
    dinner = wednesday["meals"][[s["code"] for s in week["slots"]].index("dinner")]
    assert dinner["recipe"]["name"] == "Деруни" and dinner["servings"] == 3 and dinner["conflict"] is False
    # same slot again replaces instead of duplicating
    r = client.post("/api/meal-plan/entries/", {"date": "2026-11-25", "meal": "dinner", "recipe_id": rid("shakshuka")},
                    format="json")
    assert r.status_code == 200 and MealPlanEntry.objects.count() == 1


def test_cannot_plan_recipe_that_violates_restrictions(client, user):
    set_restrictions(user, "egg_allergy")
    r = client.post("/api/meal-plan/entries/", {"date": "2026-11-25", "meal": "breakfast", "recipe_id": rid("omlet-z-ovochamy")},
                    format="json")
    assert r.status_code == 400 and "обмеженням" in str(r.json()["errors"]["recipe_id"])


def test_conflict_shown_when_restrictions_change_after_planning(client, user):
    client.post("/api/meal-plan/entries/", {"date": "2026-11-24", "meal": "breakfast", "recipe_id": rid("syrnyky")}, format="json")
    set_restrictions(user, "dairy_allergy")
    week = client.get("/api/meal-plan/?week=2026-11-24").json()
    assert week["days"][1]["meals"][0]["conflict"] is True


def test_generate_week_is_safe_and_varied(client, user):
    set_restrictions(user, "vegetarian")
    r = client.post("/api/meal-plan/generate/", {"week": "2026-11-23", "meals": ["breakfast", "lunch", "dinner"]}, format="json")
    assert r.status_code == 201
    data = r.json()
    assert data["created"] == 21 and data["ranking"]["source"] == "algorithm"
    entries = list(MealPlanEntry.objects.filter(user=user).select_related("recipe"))
    profile = profile_for_user(user)
    for e in entries:
        facts = [facts_for_ingredient(ri.ingredient) for ri in e.recipe.ingredients.all() if not ri.is_optional]
        assert evaluate(facts, profile).status != "incompatible"
    by_day = {}
    for e in entries:
        by_day.setdefault(e.date, set()).add(e.recipe_id)
    for d, ids in by_day.items():
        assert not ids & by_day.get(d - timedelta(days=1), set()), "dish repeated on consecutive days"


def test_generate_keeps_existing_entries_unless_replace(client):
    client.post("/api/meal-plan/entries/", {"date": "2026-11-23", "meal": "dinner", "recipe_id": rid("deruny")}, format="json")
    data = client.post("/api/meal-plan/generate/", {"week": "2026-11-23", "meals": ["dinner"]}, format="json").json()
    assert data["created"] == 6 and data["days"][0]["meals"][2]["recipe"]["name"] == "Деруни"
    data = client.post("/api/meal-plan/generate/", {"week": "2026-11-23", "meals": ["dinner"], "replace": True},
                       format="json").json()
    assert data["created"] == 7


def test_generate_uses_ml_ranker_when_available(client, local_ml):
    data = client.post("/api/meal-plan/generate/", {"week": "2026-11-23", "meals": ["lunch"]}, format="json").json()
    assert data["ranking"]["source"] == "ml" and data["created"] == 7


def test_combined_shopping_list_scales_sums_and_subtracts_pantry(client, user):
    # Деруни (4 servings): картопля 6 pcs, eggs 1 pcs …; planned twice with 2 servings each = 1× the recipe
    deruny = Recipe.objects.get(slug="deruny")
    potato = deruny.ingredients.get(ingredient__name="Картопля")
    for day in ("2026-11-23", "2026-11-24"):
        client.post("/api/meal-plan/entries/", {"date": day, "meal": "dinner", "recipe_id": deruny.id,
                                                 "servings": deruny.servings // 2 or 1}, format="json")
    UserIngredient.objects.create(user=user, ingredient=ing("Картопля"), quantity=Decimal(1), unit="pcs")
    data = client.get("/api/meal-plan/shopping-list/?week=2026-11-23").json()
    assert data["recipe_count"] == 2
    item = next(i for i in data["items"] if i["name"] == "Картопля")
    expected_total = float(potato.quantity) * 2 * (deruny.servings // 2) / deruny.servings
    assert item["quantity"] == pytest.approx(expected_total)
    assert item["to_buy"] == pytest.approx(expected_total - 1) and item["status"] == "partial"
    assert item["recipes"] == ["Деруни"]
    assert all(i["name"] != "Вода" for i in data["items"])


def test_shopping_list_converts_units_across_recipes(client, user):
    # Молоко: ml in one recipe, convertible to the first unit; the pantry holds 1 l
    for day, slug in (("2026-11-23", "mlyntsi"), ("2026-11-24", "vivsianka-z-bananom")):
        client.post("/api/meal-plan/entries/", {"date": day, "meal": "breakfast", "recipe_id": rid(slug)}, format="json")
    UserIngredient.objects.create(user=user, ingredient=ing("Молоко"), quantity=Decimal(1), unit="l")
    data = client.get("/api/meal-plan/shopping-list/?week=2026-11-23").json()
    milk = next(i for i in data["items"] if i["name"] == "Молоко")
    assert milk["unit"] == "ml" and milk["in_pantry"] == pytest.approx(1000)


def test_add_plan_to_shopping_list(client, user):
    client.post("/api/meal-plan/entries/", {"date": "2026-11-23", "meal": "lunch", "recipe_id": rid("borshch-pisnyi")}, format="json")
    r = client.post("/api/meal-plan/shopping-list/", {"week": "2026-11-23"}, format="json")
    assert r.status_code == 201 and r.json()["added"] > 0
    items = ShoppingListItem.objects.filter(user=user)
    assert items.filter(name="Буряк").exists()
    assert all("План 23.11" in i.source_label for i in items)
    # adding again merges instead of duplicating
    again = client.post("/api/meal-plan/shopping-list/", {"week": "2026-11-23"}, format="json").json()
    assert again["added"] == 0 and items.count() == ShoppingListItem.objects.filter(user=user).count()


def test_empty_week_cannot_be_sent_to_shopping_list(client):
    assert client.post("/api/meal-plan/shopping-list/", {"week": "2026-11-23"}, format="json").status_code == 400


def test_invalid_week_and_meal(client):
    assert client.get("/api/meal-plan/?week=завтра").status_code == 400
    r = client.post("/api/meal-plan/entries/", {"date": "2026-11-23", "meal": "brunch", "recipe_id": rid("deruny")}, format="json")
    assert r.status_code == 400


def test_clear_week(client):
    client.post("/api/meal-plan/generate/", {"week": "2026-11-23", "meals": ["dinner"]}, format="json")
    assert client.delete("/api/meal-plan/?week=2026-11-23").json()["deleted"] == 7
    assert client.get("/api/meal-plan/?week=2026-11-23").json()["entry_count"] == 0


# ---------------------------------------------------------------- isolation
def test_meal_plan_isolation(client, other_client, user, other_user):
    r = client.post("/api/meal-plan/entries/", {"date": "2026-11-23", "meal": "dinner", "recipe_id": rid("deruny")}, format="json")
    entry_id = r.json()["id"]
    assert other_client.get("/api/meal-plan/?week=2026-11-23").json()["entry_count"] == 0
    assert other_client.patch(f"/api/meal-plan/entries/{entry_id}/", {"servings": 9}, format="json").status_code == 404
    assert other_client.delete(f"/api/meal-plan/entries/{entry_id}/").status_code == 404
    assert other_client.get("/api/meal-plan/shopping-list/?week=2026-11-23").json()["recipe_count"] == 0
    assert other_client.delete("/api/meal-plan/?week=2026-11-23").json()["deleted"] == 0
    assert MealPlanEntry.objects.get(id=entry_id).servings != 9
    # other users' private recipes can neither be planned nor patched in
    secret = private_recipe(other_user)
    assert client.post("/api/meal-plan/entries/", {"date": "2026-11-24", "meal": "lunch", "recipe_id": secret.id},
                       format="json").status_code == 400
    assert client.patch(f"/api/meal-plan/entries/{entry_id}/", {"recipe_id": secret.id}, format="json").status_code == 400
    # generated plans only use visible recipes
    client.post("/api/meal-plan/generate/", {"week": "2026-11-23", "meals": ["lunch"]}, format="json")
    assert not MealPlanEntry.objects.filter(user=user, recipe=secret).exists()


def test_own_private_recipe_can_be_planned(client, user):
    mine = private_recipe(user, "Мій борщик")
    r = client.post("/api/meal-plan/entries/", {"date": "2026-11-23", "meal": "lunch", "recipe_id": mine.id}, format="json")
    assert r.status_code == 201


def test_endpoints_require_auth(anon, db):
    assert anon.get("/api/meal-plan/").status_code == 401
    assert anon.get(f"/api/recipes/{rid('deruny')}/similar/").status_code == 401
    assert anon.get("/api/recommendations/ml-metrics/").status_code == 401
