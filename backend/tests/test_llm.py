"""LLM pipeline tests. The external API is never called: providers are scripted fakes or the
OpenAI client is mocked at the SDK boundary."""
from decimal import Decimal
from unittest import mock

import pytest

from apps.catalog.models import Recipe
from apps.pantry.models import UserIngredient
from apps.recommendations.llm.base import LLMAuthError, LLMNotConfigured, LLMTimeout
from apps.recommendations.llm.factory import get_provider
from apps.recommendations.pipeline import RecommendationService, strip_unsupported_claims

from .conftest import EMPTY_PARSE, FakeProvider, ing, set_restrictions

pytestmark = pytest.mark.django_db
QUERY = "У мене є курка, рис, морква та яйця. Хочу щось ситне на вечерю без молочних продуктів, максимум за 30 хвилин."


@pytest.fixture
def pantry(user):
    for name, qty, unit in [("Куряче філе", 500, "g"), ("Рис", 1, "kg"), ("Морква", 3, "pcs"), ("Яйця", 6, "pcs"),
                            ("Цибуля", 2, "pcs"), ("Часник", 5, "pcs"), ("Соняшникова олія", 500, "ml"), ("Сіль", 200, "g")]:
        UserIngredient.objects.create(user=user, ingredient=ing(name), quantity=Decimal(qty), unit=unit)


def service(user, provider):
    return RecommendationService(user, provider_factory=lambda: provider)


@pytest.fixture(autouse=True)
def no_sleep():
    with mock.patch("apps.recommendations.llm.client.time.sleep"):
        yield


def rank_payload(ids, reason="Підходить, бо у вас є майже все."):
    return {"ranked": [{"recipe_id": rid, "rank": n + 1, "reason": reason, "adaptation_tips": None} for n, rid in enumerate(ids)],
            "generated": [], "summary": "Ось що можна приготувати."}


def recipe_id(slug):
    return Recipe.objects.get(slug=slug).id


# --------------------------------------------------------------------------- configuration
def test_missing_api_key_raises_not_configured(settings):
    settings.LLM = {**settings.LLM, "PROVIDER": "openai", "OPENAI_API_KEY": ""}
    with pytest.raises(LLMNotConfigured):
        get_provider()


def test_missing_credentials_falls_back_to_deterministic(user, pantry, settings):
    settings.LLM = {**settings.LLM, "PROVIDER": "openai", "OPENAI_API_KEY": ""}
    result = RecommendationService(user).recommend(QUERY)
    assert result["llm"]["status"] == "not_configured"
    assert "не налаштовано" in result["llm"]["message"]
    assert result["results"], "deterministic fallback must still return recommendations"
    assert result["results"][0]["name"] == "Курка з рисом і овочами"


def test_disabled_provider_and_deterministic_mode_never_call_llm(user, pantry):
    fake = FakeProvider({})
    result = service(user, fake).recommend(QUERY, mode="deterministic")
    assert fake.calls == [] and result["llm"]["status"] == "disabled"


# --------------------------------------------------------------------------- happy path
def test_valid_llm_ranking_is_blended_and_explained(user, pantry):
    target = recipe_id("smazhenyi-rys-z-yaitsem")
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [rank_payload([target], "Використовує ваш рис і яйця.")]})
    result = service(user, fake).recommend(QUERY)
    assert result["llm"]["status"] == "ok"
    item = next(r for r in result["results"] if r["recipe_id"] == target)
    assert item["reason"] == "Використовує ваш рис і яйця."
    assert item["score"]["llm_rank"] == 1
    assert item["score"]["final"] != item["score"]["deterministic"]
    # Dairy is filtered deterministically regardless of what the LLM says
    names = {r["name"] for r in result["results"]}
    assert "Сирники" not in names and "Омлет з овочами" not in names
    assert result["request_id"]


def test_llm_parse_constraints_are_merged_without_dropping_safety(user, pantry):
    parse = {**EMPTY_PARSE, "dietary_exclusions": ["gluten_free"], "max_total_time_minutes": 25}
    fake = FakeProvider({"parse": [parse], "rank": [rank_payload([])]})
    result = service(user, fake).recommend(QUERY)
    c = result["constraints"]
    assert c["max_time"] == 25  # min of rules (30) and LLM (25)
    assert "Без молочних продуктів" in c["query_restrictions"]  # from rules — kept
    assert "Без глютену" in c["query_restrictions"]  # from LLM — added


# --------------------------------------------------------------------------- invalid output
def test_invalid_json_is_repaired_once_then_falls_back(user, pantry):
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": ["це не json"]})
    result = service(user, fake).recommend(QUERY)
    assert fake.count("rank") == 2  # original + one repair attempt
    assert result["llm"]["status"] == "invalid_output"
    assert result["results"] and all(r["score"]["llm_rank"] is None for r in result["results"])


def test_schema_violation_is_rejected(user, pantry):
    bad = {"ranked": [{"recipe_id": "abc", "rank": 0, "reason": ""}]}
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [bad]})
    result = service(user, fake).recommend(QUERY)
    assert result["llm"]["status"] == "invalid_output"


def test_repair_succeeds_on_second_attempt(user, pantry):
    target = recipe_id("kurka-z-rysom-i-ovochamy")
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": ["{broken", rank_payload([target])]})
    result = service(user, fake).recommend(QUERY)
    assert result["llm"]["status"] == "ok"


def test_unknown_recipe_ids_are_ignored(user, pantry):
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [rank_payload([999999])]})
    result = service(user, fake).recommend(QUERY)
    assert all(r["recipe_id"] != 999999 for r in result["results"])
    assert any("поза списком" in w for w in result["warnings"])


def test_ranking_of_ineligible_recipe_is_impossible(user, pantry):
    """LLM tries to push a dairy recipe — it is not a candidate, so it never appears."""
    syrnyky = recipe_id("syrnyky")
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [rank_payload([syrnyky])]})
    result = service(user, fake).recommend(QUERY)
    assert syrnyky not in [r["recipe_id"] for r in result["results"]]


def test_unsupported_safety_claims_are_stripped(user, pantry):
    target = recipe_id("kurka-z-rysom-i-ovochamy")
    fake = FakeProvider({"parse": [EMPTY_PARSE],
                         "rank": [rank_payload([target], "Страва ситна. Вона повністю безпечна для алергіків.")]})
    result = service(user, fake).recommend(QUERY)
    item = next(r for r in result["results"] if r["recipe_id"] == target)
    assert "безпечн" not in item["reason"] and item["reason"].startswith("Страва ситна")
    assert any("неперевірене твердження" in w for w in result["warnings"])


def test_strip_unsupported_claims_unit():
    text, flagged = strip_unsupported_claims("Смачно. Не містить алергенів!")
    assert flagged and text == "Смачно."
    assert strip_unsupported_claims("Просто смачно.") == ("Просто смачно.", False)


# --------------------------------------------------------------------------- provider errors
def test_timeout_is_retried_with_limit_then_falls_back(user, pantry, settings):
    settings.LLM = {**settings.LLM, "MAX_RETRIES": 2}
    fake = FakeProvider({"parse": [LLMTimeout("slow")]})
    result = service(user, fake).recommend(QUERY)
    assert fake.count("parse") == 3  # 1 + 2 retries
    assert fake.count("rank") == 0  # pipeline stops calling a failing provider
    assert result["llm"]["status"] == "timeout"
    assert result["results"]


def test_auth_error_is_not_retried(user, pantry):
    fake = FakeProvider({"parse": [LLMAuthError("bad key")]})
    result = service(user, fake).recommend(QUERY)
    assert fake.count("parse") == 1
    assert result["llm"]["status"] == "auth_error"


def test_openai_sdk_errors_are_mapped(settings):
    import httpx2 as httpx
    import openai

    from apps.recommendations.llm.openai_provider import OpenAIProvider

    provider = OpenAIProvider(api_key="sk-test", model="test-model", timeout=1)
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    with mock.patch.object(provider._client.chat.completions, "create", side_effect=openai.APITimeoutError(request=req)):
        with pytest.raises(LLMTimeout):
            provider.complete_json("s", "u", task="rank")
    err = openai.AuthenticationError("nope", response=httpx.Response(401, request=req), body=None)
    with mock.patch.object(provider._client.chat.completions, "create", side_effect=err):
        with pytest.raises(LLMAuthError):
            provider.complete_json("s", "u", task="rank")


def test_openai_provider_returns_content():
    from apps.recommendations.llm.openai_provider import OpenAIProvider

    provider = OpenAIProvider(api_key="sk-test", model="test-model", timeout=1)
    fake_resp = mock.Mock(choices=[mock.Mock(message=mock.Mock(content='{"ranked": []}'))])
    with mock.patch.object(provider._client.chat.completions, "create", return_value=fake_resp) as create:
        assert provider.complete_json("sys", "usr", task="rank") == '{"ranked": []}'
        kwargs = create.call_args.kwargs
        assert kwargs["response_format"] == {"type": "json_object"} and kwargs["model"] == "test-model"


# --------------------------------------------------------------------------- caching
def test_repeated_requests_are_cached(user, pantry):
    target = recipe_id("kurka-z-rysom-i-ovochamy")
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [rank_payload([target])]})
    service(user, fake).recommend(QUERY)
    calls = len(fake.calls)
    second = service(user, fake).recommend(QUERY)
    assert len(fake.calls) == calls
    assert second["llm"]["cached"] is True


# --------------------------------------------------------------------------- generated recipes
def generated(**overrides):
    base = {
        "name": "Рис з куркою по-домашньому", "description": "Проста вечеря.", "servings": 2, "total_time_minutes": 25,
        "difficulty": "easy", "category": "main",
        "ingredients": [{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "рис", "quantity": 150, "unit": "g"},
                        {"name": "морква", "quantity": 1, "unit": "pcs"}, {"name": "сіль", "quantity": None, "unit": None}],
        "steps": ["Обсмажте курку з морквою.", "Додайте рис і воду, тушкуйте 15 хвилин."],
        "reason": "Використовує все, що у вас є.",
    }
    base.update(overrides)
    return base


def test_generated_recipe_is_validated_and_labelled(user, pantry):
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [generated()]}]})
    result = service(user, fake).recommend(QUERY)
    gen = next(r for r in result["results"] if r["source"] == "generated")
    assert gen["recipe_id"] is None and gen["is_verified"] is False and gen["provenance"] == "llm_generated"
    assert gen["missing_ingredients"] == []
    assert {i["name"] for i in gen["ingredients"]} >= {"Куряче філе", "Рис", "Морква"}
    assert any("згенеровано ШІ" in w for w in gen["warnings"])
    assert gen["diet"]["status"] == "compatible"  # every ingredient resolved and checked
    assert not Recipe.objects.filter(name="Рис з куркою по-домашньому").exists()  # never silently saved


def test_generated_recipe_with_forbidden_ingredient_is_rejected(user, pantry):
    bad = generated(ingredients=[{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "вершки", "quantity": 100, "unit": "ml"}])
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [bad]}]})
    result = service(user, fake).recommend(QUERY)
    assert not any(r["source"] == "generated" for r in result["results"])
    assert any("відхилено" in w for w in result["warnings"])


def test_generated_recipe_mentioning_forbidden_ingredient_only_in_steps_is_rejected(user, pantry):
    bad = generated(steps=["Обсмажте курку на вершковому маслі.", "Додайте рис."],
                    ingredients=[{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "рис", "quantity": 150, "unit": "g"}])
    # "вершковому маслі" -> stems to butter alias "масло"? ensure detection through alias index
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [bad]}]})
    result = service(user, fake).recommend("Щось без молочних продуктів з куркою")
    assert not any(r["source"] == "generated" for r in result["results"])


def test_generated_recipe_with_unknown_ingredient_is_blocked_for_allergy_users(user, pantry):
    set_restrictions(user, "nut_allergy")
    gen = generated(ingredients=[{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "соус песто", "quantity": 50, "unit": "g"}])
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [gen]}]})
    result = service(user, fake).recommend(QUERY)
    assert not any(r["source"] == "generated" for r in result["results"])


def test_generated_recipe_with_unknown_ingredient_is_unverified_without_allergies(user, pantry):
    gen = generated(ingredients=[{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "соус теріякі", "quantity": 50, "unit": "ml"}])
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [gen]}]})
    result = service(user, fake).recommend("вечеря з куркою")
    item = next(r for r in result["results"] if r["source"] == "generated")
    assert item["diet"]["status"] == "unverified" and item["diet"]["is_safe_for_allergies"] is False


def test_generated_recipe_exceeding_time_limit_is_rejected(user, pantry):
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [generated(total_time_minutes=90)]}]})
    result = service(user, fake).recommend(QUERY)
    assert not any(r["source"] == "generated" for r in result["results"])


def test_quantity_without_unit_is_rejected(user, pantry):
    gen = generated(ingredients=[{"name": "курка", "quantity": 300, "unit": None}, {"name": "рис", "quantity": 100, "unit": "g"}])
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [gen]}]})
    result = service(user, fake).recommend(QUERY)
    assert not any(r["source"] == "generated" for r in result["results"])


def test_save_generated_creates_private_unverified_recipe(client, user, other_client, pantry):
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [generated()]}]})
    result = service(user, fake).recommend(QUERY)
    gen = next(r for r in result["results"] if r["source"] == "generated")
    r = client.post(f"/api/recommendations/{result['request_id']}/save-generated/", {"key": gen["key"]}, format="json")
    assert r.status_code == 201
    recipe = Recipe.objects.get(id=r.data["recipe_id"])
    assert recipe.owner == user and not recipe.is_verified and recipe.provenance == "llm_generated"
    assert client.get(f"/api/recipes/{recipe.id}/").status_code == 200
    assert other_client.get(f"/api/recipes/{recipe.id}/").status_code == 404
    assert other_client.post(f"/api/recommendations/{result['request_id']}/save-generated/", {"key": gen["key"]}, format="json").status_code == 404


def test_save_generated_refuses_unresolved_ingredients(client, user, pantry):
    gen = generated(ingredients=[{"name": "курка", "quantity": 300, "unit": "g"}, {"name": "соус теріякі", "quantity": 50, "unit": "ml"}])
    fake = FakeProvider({"parse": [EMPTY_PARSE], "rank": [{"ranked": [], "generated": [gen]}]})
    result = service(user, fake).recommend("вечеря з куркою")
    key = next(r for r in result["results"] if r["source"] == "generated")["key"]
    r = client.post(f"/api/recommendations/{result['request_id']}/save-generated/", {"key": key}, format="json")
    assert r.status_code == 400 and "не розпізнано" in r.data["detail"]


def test_mock_provider_is_labelled_demo(user, pantry, settings):
    settings.LLM = {**settings.LLM, "PROVIDER": "mock"}
    result = RecommendationService(user).recommend(QUERY)
    assert result["llm"]["status"] == "demo" and "Демо" in result["llm"]["message"]
    assert result["results"][0]["reason"].startswith("Демо-режим")
