"""Real-data (Food.com) loader and session builder on a tiny file with the Kaggle column layout."""
import csv

import pytest

from apps.recommendations.ml import foodcom
from apps.recommendations.ml.features import FEATURE_NAMES
from apps.recommendations.ml.ranker import tune_gbrt

RECIPE_HEADER = ["name", "id", "minutes", "contributor_id", "submitted", "tags", "nutrition", "n_steps", "steps",
                 "description", "ingredients", "n_ingredients"]
TAGS = {"breakfast": "['breakfast', 'easy']", "soup": "['soups-stews', 'main-dish']", "dessert": "['desserts', 'easy']",
        "main": "['main-dish', 'chicken']"}
INGS = {"breakfast": "['eggs', 'milk', 'butter']", "soup": "['beets', 'cabbage', 'potato']",
        "dessert": "['flour', 'sugar', 'eggs']", "main": "['chicken breast', 'rice', 'garlic']"}


@pytest.fixture
def foodcom_dir(tmp_path):
    base = tmp_path / "foodcom"
    base.mkdir()
    kinds = list(TAGS)
    with open(base / "RAW_recipes.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(RECIPE_HEADER)
        for rid in range(1, 61):
            kind = kinds[rid % 4]
            w.writerow([f"recipe {rid}", rid, 10 + rid, 1, "2010-01-01", TAGS[kind], "[]", 4 + rid % 10, "['x']", "d",
                        INGS[kind], 3])
    with open(base / "RAW_interactions.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["user_id", "recipe_id", "date", "rating", "review"])
        # 12 users; even users love soups (5★), odd users love desserts; each rates 12 recipes over time
        for u in range(12):
            liked = [r for r in range(1, 61) if kinds[r % 4] == ("soup" if u % 2 == 0 else "dessert")]
            other = [r for r in range(1, 61) if r not in liked]
            for k in range(12):
                rid = liked[(u + k) % len(liked)] if k % 3 else other[(u * 3 + k) % len(other)]
                rating = 5 if rid in liked else (2 if k % 2 else 0)  # 0 = review without a rating → dropped
                w.writerow([u, rid, f"2015-01-{k + 1:02d}", rating, "multi-line,\nreview"])
    return base


def test_category_from_tags():
    assert foodcom.category_from_tags(["soups-stews", "main-dish"]) == "soup"
    assert foodcom.category_from_tags(["easy"]) == "other"


def test_loader_and_sessions(foodcom_dir):
    sessions, stats = foodcom.load_sessions(foodcom_dir, seed=1, min_ratings=6, max_users=None, negatives=9)
    assert 0 < stats["recipes"] <= 60 and stats["users_used"] > 0 and stats["sessions"] == len(sessions)
    assert stats["ratings"] < 12 * 12  # unrated reviews dropped
    for s in sessions:
        assert str(s.user).startswith("fc:")
        assert len(s.labels) == 10 and sum(1 for g in s.labels if g > 0) == 1
        assert set(s.features[0]) == set(FEATURE_NAMES)
        assert len(s.popularity) == len(s.labels)
    # the held-out positive is not always at the same position (no positional leak)
    assert len({s.labels.index(max(s.labels)) for s in sessions}) > 1


def test_taste_features_reflect_history(foodcom_dir):
    sessions, _ = foodcom.load_sessions(foodcom_dir, seed=1, min_ratings=6, max_users=None, negatives=9)
    pos = [f["category_affinity"] for s in sessions for f, g in zip(s.features, s.labels) if g == 3]
    neg = [f["category_affinity"] for s in sessions for f, g in zip(s.features, s.labels) if g == 0]
    assert sum(pos) / len(pos) > sum(neg) / len(neg)


def test_missing_files_mean_no_real_data(tmp_path):
    assert foodcom.find_files(tmp_path) is None
    assert foodcom.load_sessions(tmp_path) == ([], {})


def test_grouped_tuning_runs(foodcom_dir, monkeypatch):
    from apps.recommendations.ml import ranker

    monkeypatch.setattr(ranker, "SEARCH_GRID", {"n_estimators": [20], "max_depth": [2, 3], "learning_rate": [0.1],
                                                "min_samples_leaf": [5]})
    sessions, _ = foodcom.load_sessions(foodcom_dir, seed=1, min_ratings=6, max_users=None, negatives=9)
    res = tune_gbrt(sessions, seed=1, folds=2, n_jobs=1)
    assert res["configs"] == 2 and res["best_params"]["max_depth"] in (2, 3)
    assert res["table"][0]["cv_ndcg@5"] >= res["table"][-1]["cv_ndcg@5"]
