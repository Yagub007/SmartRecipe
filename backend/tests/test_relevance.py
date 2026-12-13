"""Regression tests for request relevance and honest availability.

Reported bug: for «курка макарони і сир. хочу щось ситне» with an EMPTY kitchen the app returned
«Гречка з грибами» (39/100) first, then «Курка з рисом» and «Курячі котлети». Root causes:
* water (an always-available basic) counted as an available ingredient → 17% "availability";
* constant time (no limit) and history (no interactions) points were the same for every recipe;
* the request's ingredients were only 1 of 4 equally weighted "keyword" signals inside a 15% component.
"""
from decimal import Decimal

import pytest

from apps.pantry.models import UserIngredient
from apps.recommendations.llm.base import LLMNotConfigured
from apps.recommendations.pipeline import RecommendationService
from apps.recommendations.query_parser import parse_query
from apps.catalog.normalization import build_index

from .conftest import EMPTY_PARSE, FakeProvider, ing

QUERY = "курка макарони і сир. хочу щось ситне"


def not_configured():
    raise LLMNotConfigured("no key")


def run(user, query=QUERY, provider_factory=not_configured, **kw):
    return RecommendationService(user, provider_factory=provider_factory).recommend(query, **kw)


@pytest.mark.django_db
def test_chicken_pasta_cheese_query_ranks_matching_recipe_first(user):
    res = run(user)
    names = [r["name"] for r in res["results"]]
    assert names[0] == "Паста з куркою та сиром"
    assert res["results"][0]["matched_request_ingredients"] == ["Куряче філе", "Макарони", "Твердий сир"]
    # Every shown recipe contains at least one requested ingredient; buckwheat is gone.
    assert all(r["matches_request"] for r in res["results"])
    assert "Гречка з грибами та цибулею" not in names
    assert res["relevance"]["unrelated_hidden"] > 0
    # Partial matches rank below full matches.
    scores = [r["score"]["final"] for r in res["results"]]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] - scores[-1] > 10


@pytest.mark.django_db
def test_empty_pantry_never_claims_ingredients_are_available(user):
    res = run(user)
    assert res["pantry"]["is_empty"] is True and res["pantry"]["message"]
    assert res["pantry"]["declared_available"] == []
    for r in res["results"]:
        assert r["available_ingredients"] == []
        assert r["availability"]["known"] is False
        assert r["availability"]["coverage"] is None and r["availability"]["have"] is None
        avail = next(c for c in r["score"]["components"] if c["key"] == "availability")
        assert avail["applicable"] is False and avail["contribution"] == 0
        assert any("наявність невідома" in h for h in r["highlights"])
        # basics are listed separately, never as "available"
        assert "Вода" not in r["available_ingredients"]


@pytest.mark.django_db
def test_mentioned_ingredients_are_wishes_not_pantry(user):
    """Mentioning an ingredient must not mark it as owned."""
    res = run(user, "хочу пасту з куркою")
    top = res["results"][0]
    assert all(i["status"] != "available" for i in top["ingredients"])
    assert res["constraints"]["declared_available"] == []


@pytest.mark.django_db
def test_explicit_availability_phrase_is_respected(user):
    res = run(user, "Хочу щось ситне. У мене є курка і сир")
    assert set(res["pantry"]["declared_available"]) == {"Куряче філе", "Твердий сир"}
    top = next(r for r in res["results"] if r["name"] == "Паста з куркою та сиром")
    statuses = {i["name"]: i["status"] for i in top["ingredients"]}
    assert statuses["Куряче філе"] == "declared" and statuses["Твердий сир"] == "declared"
    assert statuses["Макарони"] == "missing"
    assert top["availability"]["known"] is True


@pytest.mark.django_db
def test_parser_declared_scope():
    """«Хочу пасту. У мене є курка» → pasta is a wish, chicken is declared."""
    idx = build_index()
    q = parse_query("Хочу пасту. У мене є курка", idx)
    names = {idx.names[i] for i in q.declared_available_ids}
    assert names == {"Куряче філе"}
    assert {idx.names[i] for i in q.include_ingredient_ids} == {"Макарони", "Куряче філе"}


@pytest.mark.django_db
@pytest.mark.parametrize("text,expected", [
    ("курку з макаронами та сиром", {"Куряче філе", "Макарони", "Твердий сир"}),
    ("куркою, пастою і пармезаном", {"Куряче філе", "Макарони", "Твердий сир"}),
    ("спагеті з сиром", {"Макарони", "Твердий сир"}),
    ("курятина та спагеті", {"Куряче філе", "Макарони"}),
])
def test_ukrainian_inflections_and_synonyms(text, expected):
    idx = build_index()
    q = parse_query(text, idx)
    assert {idx.names[i] for i in q.include_ingredient_ids} == expected


@pytest.mark.django_db
def test_pantry_items_are_counted_and_missing_is_accurate(user):
    UserIngredient.objects.create(user=user, ingredient=ing("Куряче філе"), quantity=Decimal(500), unit="g")
    UserIngredient.objects.create(user=user, ingredient=ing("Макарони"), quantity=Decimal(100), unit="g")  # need 250
    res = run(user)
    top = next(r for r in res["results"] if r["name"] == "Паста з куркою та сиром")
    st = {i["name"]: i for i in top["ingredients"]}
    assert st["Куряче філе"]["status"] == "available"
    assert st["Макарони"]["status"] == "partial" and st["Макарони"]["missing_quantity"] == 150
    # required non-basic: pasta, chicken, cheese, cream, garlic, olive oil, salt = 7 (pepper, greens optional)
    assert top["availability"]["required"] == 7
    assert top["availability"]["have"] == 1
    assert top["availability"]["missing_count"] == 6
    assert set(top["missing_ingredients"]) == {"Макарони", "Твердий сир", "Вершки", "Часник", "Оливкова олія", "Сіль"}
    assert any(h == "Потрібно докупити 6 інгредієнтів" for h in top["highlights"])


@pytest.mark.django_db
def test_displayed_score_equals_backend_components(user):
    res = run(user)
    for r in res["results"]:
        total = sum(c["contribution"] for c in r["score"]["components"])
        assert abs(total - r["score"]["deterministic"]) < 0.6
        # without LLM the shown score IS the deterministic one
        assert r["score"]["final"] == r["score"]["deterministic"]
        assert r["ranking_source"] == "algorithm"


@pytest.mark.django_db
def test_explanations_are_user_facing_not_fractions(user):
    res = run(user)
    for r in res["results"]:
        assert not any("/" in h for h in r["highlights"])
        assert r["highlights"][0].startswith(("Відповідає вашому запиту", "Частково відповідає"))
        assert any(h.startswith("Приготування — ") for h in r["highlights"])


@pytest.mark.django_db
def test_no_direct_match_falls_back_to_all_eligible(user):
    res = run(user, "щось із креветками і тофу", category="dessert")
    assert res["relevance"]["no_direct_match"] is True
    assert res["relevance"]["unrelated_hidden"] == 0


@pytest.mark.django_db
def test_llm_status_is_explicit_and_deterministic_results_not_labelled_ai(user):
    res = run(user)
    assert res["llm"]["status"] == "not_configured"
    assert "ключа API" in res["llm"]["message"]
    assert res["ranking"]["source"] == "algorithm"


@pytest.mark.django_db
def test_llm_ranking_is_labelled_and_receives_request_context(user):
    def factory():
        return provider

    res0 = run(user, mode="deterministic")
    ids = [r["recipe_id"] for r in res0["results"]]
    provider = FakeProvider({
        "parse": [{**EMPTY_PARSE, "mentioned_ingredients": ["курка", "макарони", "сир"], "preferences": ["ситне"]}],
        "rank": [{"ranked": [{"recipe_id": rid, "rank": n + 1, "reason": "Підходить під ваш запит."}
                             for n, rid in enumerate(ids)], "generated": [], "summary": "Ок"}],
    })
    provider.is_demo = False
    res = run(user, provider_factory=factory)
    assert res["llm"]["status"] == "ok"
    assert res["ranking"]["source"] == "llm"
    assert all(r["ranking_source"] == "llm" for r in res["results"])
    import json
    rank_payload = json.loads(next(u for t, u in provider.calls if t == "rank"))
    assert rank_payload["pantry_is_empty"] is True
    assert rank_payload["available_ingredients"] == []
    assert set(rank_payload["requested_ingredients"]) == {"Куряче філе", "Макарони", "Твердий сир"}
    assert all("contains_requested" in c for c in rank_payload["candidates"])


@pytest.mark.django_db
def test_generated_recipe_relevance_is_scored_against_request(user):
    provider = FakeProvider({
        "parse": [EMPTY_PARSE],
        "rank": [{"ranked": [], "summary": None, "generated": [{
            "name": "Курка з макаронами під сиром", "description": "Швидка вечеря.", "servings": 2,
            "total_time_minutes": 30, "difficulty": "easy", "category": "main",
            "ingredients": [{"name": "куряче філе", "quantity": 300, "unit": "g"},
                            {"name": "макарони", "quantity": 200, "unit": "g"},
                            {"name": "твердий сир", "quantity": 80, "unit": "g"}],
            "steps": ["Відваріть макарони.", "Обсмажте курку.", "Змішайте й посипте сиром."],
            "reason": "Містить усі продукти з вашого запиту."}]}],
    })
    res = run(user, provider_factory=lambda: provider)
    gen = next(r for r in res["results"] if r["source"] == "generated")
    assert gen["matched_request_ingredients"] == ["Куряче філе", "Макарони", "Твердий сир"]
    assert gen["matches_request"] is True
    assert gen["available_ingredients"] == []  # empty pantry: no availability claims
    assert gen["ranking_source"] == "llm"


@pytest.mark.django_db
def test_llm_status_endpoint_never_leaks_key(client, settings):
    settings.LLM = {**settings.LLM, "PROVIDER": "openai", "OPENAI_API_KEY": "sk-secret-value"}
    r = client.get("/api/recommendations/llm-status/")
    assert r.status_code == 200 and r.data["status"] == "ready"
    assert "sk-secret" not in str(r.data)
    settings.LLM = {**settings.LLM, "OPENAI_API_KEY": ""}
    assert client.get("/api/recommendations/llm-status/").data["status"] == "not_configured"
