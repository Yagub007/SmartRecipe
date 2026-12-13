from decimal import Decimal

import pytest

from apps.catalog.models import Recipe
from apps.pantry.models import ShoppingListItem, UserIngredient

from .conftest import ing, set_restrictions

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------------------- pantry
def test_pantry_crud_and_merge(client):
    rice = ing("Рис")
    r = client.post("/api/pantry/", {"ingredient_id": rice.id, "quantity": "500", "unit": "g"}, format="json")
    assert r.status_code == 201 and r.data["display"] == "500 г"
    r2 = client.post("/api/pantry/", {"ingredient_id": rice.id, "quantity": "1", "unit": "kg"}, format="json")
    assert r2.status_code == 200 and r2.data["merged"] and r2.data["quantity"] == 1500
    item_id = r.data["id"]
    p = client.patch(f"/api/pantry/{item_id}/", {"quantity": "250", "expires_at": "2030-01-01"}, format="json")
    assert p.status_code == 200 and p.data["quantity"] == 250
    assert client.delete(f"/api/pantry/{item_id}/").status_code == 204
    assert client.get("/api/pantry/").data == []


def test_pantry_rejects_unsafe_unit_and_bad_quantity(client):
    flour = ing("Борошно пшеничне")
    r = client.post("/api/pantry/", {"ingredient_id": flour.id, "quantity": "2", "unit": "pcs"}, format="json")
    assert r.status_code == 400 and "перерахунку" in r.data["errors"]["unit"][0]
    r = client.post("/api/pantry/", {"ingredient_id": flour.id, "quantity": "-1", "unit": "g"}, format="json")
    assert r.status_code == 400 and "більшою за нуль" in r.data["errors"]["quantity"][0]
    eggs = ing("Яйця")  # has piece weight: grams allowed
    assert client.post("/api/pantry/", {"ingredient_id": eggs.id, "quantity": "110", "unit": "g"}, format="json").status_code == 201


def test_pantry_stats(client, user):
    from datetime import date, timedelta

    UserIngredient.objects.create(user=user, ingredient=ing("Молоко"), quantity=1, unit="l", expires_at=date.today() + timedelta(days=1))
    UserIngredient.objects.create(user=user, ingredient=ing("Рис"), quantity=1, unit="kg", expires_at=date.today() - timedelta(days=1))
    s = client.get("/api/pantry/stats/").data
    assert s["total"] == 2 and s["expired_count"] == 1 and len(s["expiring_soon"]) == 1


def test_ingredient_search(client):
    r = client.get("/api/ingredients/", {"search": "томати"})
    assert r.data["results"][0]["name"] == "Помідор"
    r = client.get("/api/ingredients/", {"search": "кур"})
    assert "Куряче філе" in [i["name"] for i in r.data["results"]]
    eggs = next(i for i in client.get("/api/ingredients/", {"search": "яйця"}).data["results"] if i["name"] == "Яйця")
    assert set(eggs["supported_units"]) >= {"pcs", "g"}
    assert eggs["allergens"][0]["code"] == "eggs"


# --------------------------------------------------------------------------- recipes & favourites
def test_recipe_list_filters_and_diet_status(client, user):
    set_restrictions(user, "vegan")
    r = client.get("/api/recipes/", {"category": "soup"})
    assert r.status_code == 200 and all(x["category"] == "soup" for x in r.data["results"])
    compat = client.get("/api/recipes/", {"compatible": "1", "page_size": 100}).data["results"]
    assert compat and all(x["diet"]["status"] != "incompatible" for x in compat)
    assert "Сирники" not in [x["name"] for x in compat]
    fast = client.get("/api/recipes/", {"max_time": 15, "page_size": 100}).data["results"]
    assert all(x["total_time"] <= 15 for x in fast)
    search = client.get("/api/recipes/", {"search": "буряк"}).data["results"]
    assert any(x["name"] == "Борщ пісний" for x in search)


def test_recipe_detail_scaling_and_availability(client, user):
    UserIngredient.objects.create(user=user, ingredient=ing("Рис"), quantity=Decimal("300"), unit="g")
    rid = Recipe.objects.get(slug="kurka-z-rysom-i-ovochamy").id
    d = client.get(f"/api/recipes/{rid}/").data
    rice = next(i for i in d["ingredients"] if i["name"] == "Рис")
    assert rice["status"] == "available"
    d2 = client.get(f"/api/recipes/{rid}/", {"servings": 6}).data
    rice2 = next(i for i in d2["ingredients"] if i["name"] == "Рис")
    assert rice2["quantity"] == 400 and rice2["status"] == "partial" and rice2["missing_quantity"] == 100
    assert client.get(f"/api/recipes/{rid}/", {"servings": 0}).status_code == 400


def test_favorites(client):
    rid = Recipe.objects.get(slug="deruny").id
    assert client.post("/api/favorites/", {"recipe_id": rid}, format="json").status_code == 201
    assert client.post("/api/favorites/", {"recipe_id": rid}, format="json").status_code == 200
    favs = client.get("/api/favorites/").data
    assert favs["count"] == 1 and favs["results"][0]["is_favorite"]
    assert client.get("/api/favorites/", {"search": "борщ"}).data["count"] == 0
    assert client.delete(f"/api/favorites/{rid}/").status_code == 204
    assert client.delete(f"/api/favorites/{rid}/").status_code == 404


def test_interactions_affect_history_score(client, user):
    rid = Recipe.objects.get(slug="deruny").id
    before = client.get(f"/api/recipes/{rid}/").data["score"]["deterministic"]
    client.post(f"/api/recipes/{rid}/interactions/", {"kind": "dismiss"}, format="json")
    after = client.get(f"/api/recipes/{rid}/").data["score"]["deterministic"]
    assert after < before


# --------------------------------------------------------------------------- shopping list
def test_shopping_list_from_recipe_and_dedup(client, user):
    UserIngredient.objects.create(user=user, ingredient=ing("Рис"), quantity=Decimal("100"), unit="g")
    rid = Recipe.objects.get(slug="kurka-z-rysom-i-ovochamy").id
    r = client.post("/api/shopping-list/from-recipe/", {"recipe_id": rid}, format="json")
    assert r.status_code == 201
    items = {i["name"]: i for i in client.get("/api/shopping-list/").data}
    assert items["Рис"]["quantity"] == 100  # only the deficit
    assert "Вода" not in items and "Чорний перець мелений" not in items  # assumed / optional
    # second time: merged, not duplicated
    r2 = client.post("/api/shopping-list/from-recipe/", {"recipe_id": rid}, format="json")
    assert r2.data["added"] == 0 and r2.data["merged"] > 0
    assert ShoppingListItem.objects.filter(user=user, name="Рис").count() == 1
    assert ShoppingListItem.objects.get(user=user, name="Рис").quantity == 200


def test_shopping_list_manual_edit_purchase_move(client, user):
    chicken = ing("Куряче філе")
    r = client.post("/api/shopping-list/", {"ingredient_id": chicken.id, "quantity": "300", "unit": "g"}, format="json")
    merged = client.post("/api/shopping-list/", {"ingredient_id": chicken.id, "quantity": "0.2", "unit": "kg"}, format="json")
    assert merged.data["merged"] and merged.data["quantity"] == 500
    free = client.post("/api/shopping-list/", {"name": "Серветки"}, format="json")
    assert free.status_code == 201
    client.patch(f"/api/shopping-list/{r.data['id']}/", {"is_purchased": True}, format="json")
    client.patch(f"/api/shopping-list/{free.data['id']}/", {"is_purchased": True}, format="json")
    moved = client.post("/api/shopping-list/move-to-pantry/").data
    assert moved["moved"] == 1 and moved["skipped"] == ["Серветки"]
    assert UserIngredient.objects.get(user=user, ingredient=chicken).quantity == 500
    assert client.post("/api/shopping-list/clear-purchased/").data["deleted"] == 1
    assert client.post("/api/shopping-list/", {}, format="json").status_code == 400


def test_shopping_list_from_generated_items(client):
    r = client.post("/api/shopping-list/from-recipe/", {"items": [{"name": "Кокосове молоко", "quantity": 200, "unit": "ml"}],
                                                         "source_label": "Ідея від ШІ"}, format="json")
    assert r.status_code == 201 and r.data["added"] == 1


# --------------------------------------------------------------------------- recommendations API
def test_recommendation_endpoint_and_history(client, user):
    UserIngredient.objects.create(user=user, ingredient=ing("Куряче філе"), quantity=500, unit="g")
    r = client.post("/api/recommendations/", {"query": "Швидка вечеря з куркою", "max_time": 40}, format="json")
    assert r.status_code == 200
    assert r.data["llm"]["status"] == "not_configured"  # tests never hit a real LLM
    assert r.data["results"] and all("components" in x["score"] for x in r.data["results"])
    h = client.get("/api/recommendations/history/").data
    assert h["count"] == 1 and h["results"][0]["query_text"] == "Швидка вечеря з куркою"
    detail = client.get(f"/api/recommendations/{r.data['request_id']}/")
    assert detail.status_code == 200 and detail.data["results"]


def test_recommendation_input_validation(client):
    assert client.post("/api/recommendations/", {"query": "x" * 600}, format="json").status_code == 400
    assert client.post("/api/recommendations/", {"max_time": 1}, format="json").status_code == 400
    assert client.post("/api/recommendations/", {"category": "brunch"}, format="json").status_code == 400


def test_allergy_users_never_get_unsafe_or_unverified_recipes(client, user):
    set_restrictions(user, "nut_allergy", "egg_allergy", "dairy_allergy")
    r = client.post("/api/recommendations/", {"query": "", "mode": "deterministic"}, format="json")
    assert r.status_code == 200
    for item in r.data["results"]:
        assert item["diet"]["status"] == "compatible", item["name"]
    names = [x["name"] for x in r.data["results"]]
    for unsafe in ["Салат з буряка з горіхами та часником", "Омлет з овочами", "Курячі котлети", "Сирники"]:
        assert unsafe not in names


def test_featured(client):
    r = client.get("/api/recommendations/featured/")
    assert r.status_code == 200 and len(r.data["results"]) > 0


def test_health(anon):
    assert anon.get("/api/health/").data == {"status": "ok"}
