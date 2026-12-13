"""Own ML models: dataset, query classifier, extraction, learning-to-rank, explanations, fallback."""
import json

import numpy as np
import pytest

from apps.catalog.models import Ingredient
from apps.recommendations.llm.factory import describe_configuration
from apps.recommendations.ml import dataset as ds
from apps.recommendations.ml.bundle import ModelUnavailable, clear_cache, load_bundle
from apps.recommendations.ml.explain import explain
from apps.recommendations.ml.extract import extract_servings, extract_time
from apps.recommendations.ml.features import FEATURE_NAMES, vectorize
from apps.recommendations.ml.intent import understand
from apps.recommendations.ml.ranker import contributions, evaluate_rankings, ndcg_at_k, precision_at_k
from apps.recommendations.ml.simulation import simulate

from .conftest import set_restrictions


# ---------------------------------------------------------------- dataset
def test_handwritten_dataset_is_valid_and_labelled():
    rows = ds.load_handwritten()
    assert len(rows) >= 150
    for r in rows:
        assert r["text"].strip()
        for group, labels in ds.GROUPS.items():
            assert set(r[group]) <= set(labels)


def test_augmentation_is_deterministic_and_labelled():
    a, b = ds.augment(300, seed=1), ds.augment(300, seed=1)
    assert a == b
    assert ds.augment(300, seed=2) != a
    assert len({r["text"].lower() for r in a}) == len(a)  # no duplicates
    for r in a:
        assert r["categories"] or r["diets"] or r["prefs"] or r["time"] or r["servings"]


def test_splits_do_not_overlap():
    splits = ds.build_splits(seed=3, n_augmented=400)
    train = {r["text"] for r in splits["train"]}
    assert not train & {r["text"] for r in splits["test_handwritten"]}
    assert not train & {r["text"] for r in splits["test_augmented"]}


# ---------------------------------------------------------------- extraction
@pytest.mark.parametrize("text,expected", [
    ("до 30 хвилин", 30), ("хвилин за 40", 40), ("за пів години", 30), ("півгодини", 30),
    ("за півтори години", 90), ("за годину", 60), ("до години", 60), ("за двадцять пʼять хвилин", 25),
    ("2 години", 120), ("дві години", 120), ("суп на чотирьох", None), ("", None),
])
def test_extract_time(text, expected):
    assert extract_time(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("на 4 порції", 4), ("для 3 осіб", 3), ("на двох", 2), ("на чотирьох", 4), ("нас шестеро", 6),
    ("нас буде 8", 8), ("на чотири порції", 4), ("удвох", 2), ("на всю сімʼю", None), ("до 30 хвилин", None),
])
def test_extract_servings(text, expected):
    assert extract_servings(text) == expected


# ---------------------------------------------------------------- classifier
def test_classifier_understands_paraphrases(ml_bundle):
    model = ml_bundle["intent"]
    parsed = understand(model, "веганський суп на чотирьох")
    assert "soup" in parsed["meal_categories"] and "vegan" in parsed["dietary_exclusions"]
    assert parsed["servings"] == 4
    # phrasing the rule parser does not know
    assert "breakfast" in understand(model, "щось на ранок")["meal_categories"]
    assert "vegan" in understand(model, "рослинна страва")["dietary_exclusions"]
    assert "швидко" in understand(model, "на скору руку")["preferences"]
    assert understand(model, "щось до 25 хв")["max_total_time_minutes"] == 25


def test_ingredient_exclusion_is_not_a_diet(ml_bundle):
    assert understand(ml_bundle["intent"], "суп без цибулі")["dietary_exclusions"] == []


def test_classifier_metrics_beat_rules(ml_bundle):
    hw = ml_bundle["metrics"]["intent"]["test_handwritten"]
    for group in ("categories", "diets", "prefs"):
        assert hw["ml"][group]["micro_f1"] >= hw["rules"][group]["micro_f1"]
        assert hw["rules+ml"][group]["micro_recall"] >= hw["rules"][group]["micro_recall"]
    assert hw["ml"]["diets"]["micro_f1"] >= 0.85


# ---------------------------------------------------------------- ranker
def test_ranking_metrics_by_hand():
    assert ndcg_at_k([3, 2, 0], [3, 2, 0], 3) == pytest.approx(1.0)
    assert ndcg_at_k([0, 2, 3], [3, 2, 0], 3) < 0.7
    assert precision_at_k([3, 0, 2, 0], 2) == 0.5
    res = evaluate_rankings([([0.9, 0.1, 0.5], [3, 0, 2]), ([1, 1], [0, 0])])
    assert res["queries"] == 1 and res["ndcg@3"] == pytest.approx(1.0) and res["mrr"] == 1.0


def test_contributions_sum_exactly_to_prediction(ml_bundle):
    model = ml_bundle["ranker"]["model"]
    rng = np.random.default_rng(0)
    X = rng.uniform(-1, 3, size=(25, len(FEATURE_NAMES)))
    for x, pred in zip(X, model.predict(X)):
        bias, contrib = contributions(model, x)
        assert bias + contrib.sum() == pytest.approx(pred, abs=1e-9)


def test_simulation_and_training_are_reproducible(db, ml_bundle_small_factory):
    a = simulate(n_users=5, sessions_per_user=2, seed=11)
    b = simulate(n_users=5, sessions_per_user=2, seed=11)
    assert [s.labels for s in a] == [s.labels for s in b]
    assert [s.features for s in a] == [s.features for s in b]
    m1, m2 = ml_bundle_small_factory(), ml_bundle_small_factory()
    X = vectorize([f for s in a for f in s.features])
    assert np.array_equal(m1["ranker"]["model"].predict(X), m2["ranker"]["model"].predict(X))


def test_learned_ranker_beats_baseline_for_users_with_history(ml_bundle):
    res = ml_bundle["metrics"]["ranker"]["test"]["with_history"]
    assert res["gbrt"]["ndcg@3"] > res["baseline"]["ndcg@3"]
    for value in res["gbrt"].values():
        assert value >= 0


def test_explanations_are_ukrainian_templates_without_safety_claims():
    f = {name: -1.0 for name in FEATURE_NAMES} | {"requested_share": 1.0, "coverage": 1.0, "missing_count": 0.0,
                                                   "dismissed": 0.0, "favorite": 0.0, "cooked": 0.0}
    contrib = np.zeros(len(FEATURE_NAMES))
    contrib[FEATURE_NAMES.index("requested_share")] = 0.6
    contrib[FEATURE_NAMES.index("coverage")] = 0.3
    reason, factors = explain(f, contrib, {"matched": ["Куряче філе"]})
    assert reason.startswith("ML-модель обрала, бо містить продукти з вашого запиту: куряче філе")
    assert "усі потрібні продукти вже є" in reason
    assert "безпечн" not in reason.lower()
    assert factors[0]["feature"] == "requested_share" and factors[0]["label"]


# ---------------------------------------------------------------- integration with the pipeline
def test_local_provider_ranks_and_explains(client, local_ml):
    r = client.post("/api/recommendations/", {"query": "Хочу щось ситне на вечерю, до 40 хвилин"}, format="json").json()
    assert r["llm"]["status"] == "ok" and r["llm"]["provider"] == "local"
    assert r["ranking"]["source"] == "ml"
    assert r["results"]
    for item in r["results"]:
        assert item["ranking_source"] == "ml" and item["reason_source"] == "ml"
        assert item["reason"].startswith("ML-модель")
        assert item["score"]["model"] is not None and item["ml_factors"]


def test_ml_parse_adds_constraints_the_rules_miss(client, local_ml):
    r = client.post("/api/recommendations/", {"query": "рослинна вечеря"}, format="json").json()
    assert "Веганське" in r["constraints"]["query_restrictions"]
    for item in r["results"]:
        assert item["diet"]["status"] != "incompatible"
        origins = set(Ingredient.objects.filter(id__in=[i["ingredient_id"] for i in item["ingredients"]])
                      .values_list("animal_origin", flat=True))
        assert origins <= {"none"}


def test_ml_never_overrides_allergy_safety(client, user, local_ml):
    set_restrictions(user, "dairy_allergy")
    r = client.post("/api/recommendations/", {"query": "щось ситне з сиром"}, format="json").json()
    assert r["ranking"]["source"] == "ml"
    for item in r["results"]:
        assert item["diet"]["status"] == "compatible"
        for ing in Ingredient.objects.filter(id__in=[i["ingredient_id"] for i in item["ingredients"]]):
            assert ing.animal_origin != "dairy"


def test_llm_status_reports_local_model(client, local_ml):
    s = client.get("/api/recommendations/llm-status/").json()
    assert s["status"] == "ready" and s["provider"] == "local"


def test_ml_metrics_endpoint(client, local_ml):
    m = client.get("/api/recommendations/ml-metrics/").json()
    assert m["available"] and m["model_id"].startswith("smartrecipe-ml-v2")
    assert {row["group"] for row in m["intent"]["handwritten"]} == {"categories", "diets", "prefs"}
    assert "baseline" in m["ranker"]["subsets"]["all"] and m["ranker"]["feature_importances"]


# ---------------------------------------------------------------- fallback
def test_missing_model_falls_back_to_deterministic(client, settings, tmp_path):
    settings.LLM = {**settings.LLM, "PROVIDER": "local"}
    settings.ML = {**settings.ML, "MODEL_PATH": str(tmp_path / "nope.joblib")}
    clear_cache()
    r = client.post("/api/recommendations/", {"query": "суп"}, format="json").json()
    assert r["llm"]["status"] == "not_configured" and "ML-моделі" in r["llm"]["message"]
    assert r["ranking"]["source"] == "algorithm" and r["results"]
    assert all(i["ranking_source"] == "algorithm" for i in r["results"])
    assert describe_configuration()["status"] == "not_configured"
    assert client.get("/api/recommendations/ml-metrics/").json()["available"] is False


def test_corrupt_or_foreign_model_file_falls_back(client, settings, tmp_path):
    import joblib

    settings.LLM = {**settings.LLM, "PROVIDER": "local"}
    bad = tmp_path / "bad.joblib"
    bad.write_bytes(b"not a model")
    settings.ML = {**settings.ML, "MODEL_PATH": str(bad)}
    clear_cache()
    with pytest.raises(ModelUnavailable):
        load_bundle()
    assert client.post("/api/recommendations/", {"query": "суп"}, format="json").json()["ranking"]["source"] == "algorithm"
    old = tmp_path / "old.joblib"
    joblib.dump({"schema": 0}, old)
    settings.ML = {**settings.ML, "MODEL_PATH": str(old)}
    with pytest.raises(ModelUnavailable):
        load_bundle()


def test_runtime_model_error_falls_back(client, local_ml, monkeypatch):
    from apps.recommendations.ml import intent

    def boom(*a, **k):
        raise RuntimeError("broken")

    monkeypatch.setattr(intent, "understand", boom)
    r = client.post("/api/recommendations/", {"query": "суп на обід"}, format="json").json()
    assert r["llm"]["status"] == "model_error" and r["ranking"]["source"] == "algorithm" and r["results"]


def test_features_use_only_own_history(user, other_user):
    from apps.catalog.models import FavoriteRecipe, Recipe
    from apps.recommendations.engine import load_user_context
    from apps.recommendations.ml.features import core_ingredient_ids, taste_from_context

    FavoriteRecipe.objects.create(user=other_user, recipe=Recipe.objects.get(slug="syrnyky"))
    taste = taste_from_context(load_user_context(user), core_ingredient_ids())
    assert taste.positives == 0 and not taste.ingredient_weights


def test_metrics_file_written_next_to_model(ml_bundle_path):
    data = json.loads(ml_bundle_path.with_name(ml_bundle_path.stem + ".metrics.json").read_text(encoding="utf-8"))
    assert data["model_id"].startswith("smartrecipe-ml-v2")
