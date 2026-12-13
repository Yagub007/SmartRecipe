"""Users must never see or modify another user's private data."""
import pytest

from apps.catalog.models import FavoriteRecipe, Recipe
from apps.pantry.models import ShoppingListItem, UserIngredient

from .conftest import ing

pytestmark = pytest.mark.django_db


def test_pantry_isolation(client, other_client, user):
    item = UserIngredient.objects.create(user=user, ingredient=ing("Рис"), quantity=1, unit="kg")
    assert other_client.get("/api/pantry/").data == []
    assert other_client.get(f"/api/pantry/{item.id}/").status_code == 404
    assert other_client.patch(f"/api/pantry/{item.id}/", {"quantity": 5}, format="json").status_code == 404
    assert other_client.delete(f"/api/pantry/{item.id}/").status_code == 404
    item.refresh_from_db()
    assert item.quantity == 1


def test_shopping_list_isolation(other_client, user):
    item = ShoppingListItem.objects.create(user=user, name="Хліб")
    assert other_client.get("/api/shopping-list/").data == []
    assert other_client.patch(f"/api/shopping-list/{item.id}/", {"is_purchased": True}, format="json").status_code == 404
    assert other_client.delete(f"/api/shopping-list/{item.id}/").status_code == 404


def test_favorites_and_history_isolation(client, other_client, user):
    rid = Recipe.objects.get(slug="deruny").id
    FavoriteRecipe.objects.create(user=user, recipe_id=rid)
    assert other_client.get("/api/favorites/").data["count"] == 0
    assert other_client.delete(f"/api/favorites/{rid}/").status_code == 404
    req_id = client.post("/api/recommendations/", {"query": "суп"}, format="json").data["request_id"]
    assert other_client.get("/api/recommendations/history/").data["count"] == 0
    assert other_client.get(f"/api/recommendations/{req_id}/").status_code == 404


def test_private_recipes_isolation(client, other_client, user):
    private = Recipe.objects.create(name="Мій секретний рецепт", slug="secret", prep_time=1, cook_time=1, category="main",
                                    is_verified=False, owner=user, provenance="llm_generated")
    assert client.get(f"/api/recipes/{private.id}/").status_code == 200
    assert other_client.get(f"/api/recipes/{private.id}/").status_code == 404
    names = [r["name"] for r in other_client.get("/api/recipes/", {"page_size": 100}).data["results"]]
    assert "Мій секретний рецепт" not in names
    assert other_client.post("/api/favorites/", {"recipe_id": private.id}, format="json").status_code == 404
    assert other_client.post("/api/shopping-list/from-recipe/", {"recipe_id": private.id}, format="json").status_code == 404


def test_restrictions_and_exclusions_isolation(client, other_client):
    client.put("/api/users/restrictions/", {"codes": ["vegan"]}, format="json")
    tomato = ing("Помідор")
    ex = client.post("/api/users/exclusions/", {"ingredient_id": tomato.id}, format="json").data
    assert other_client.get("/api/users/restrictions/").data == []
    assert other_client.get("/api/users/exclusions/").data == []
    assert other_client.delete(f"/api/users/exclusions/{ex['id']}/").status_code == 404
