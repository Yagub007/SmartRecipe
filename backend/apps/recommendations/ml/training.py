"""Reproducible training + evaluation of both models (``python manage.py train_models``).

Everything is seeded: the augmented query set, the train/test splits, the simulated users and the
models, so the same seed and catalog give the same metrics.
"""
from __future__ import annotations

import hashlib
import json
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from apps.catalog.normalization import IngredientIndex

from ..query_parser import parse_query
from . import dataset as ds
from .bundle import SCHEMA_VERSION, save_bundle
from .extract import extract_servings, extract_time
from .features import FEATURE_NAMES, vectorize
from .intent import predict_labels, top_terms, train_intent
from .ranker import DEFAULT_PARAMS, evaluate_rankings, feature_importances, train_gbrt, train_linear, tune_gbrt
from .simulation import simulate

GENERATED_DIR = ds.DATA_DIR / "generated"
PRODUCTION_TOP_N = 8
PRODUCTION_BLEND = 0.5


# ---------------------------------------------------------------- intent evaluation
def _group_metrics(gold: list[list[str]], pred: list[list[str]], labels: list[str]) -> dict:
    from sklearn.metrics import precision_recall_fscore_support
    from sklearn.preprocessing import MultiLabelBinarizer

    mlb = MultiLabelBinarizer(classes=labels)
    G, P = mlb.fit_transform(gold), mlb.transform(pred)
    out = {}
    for avg in ("micro", "macro"):
        p, r, f, _ = precision_recall_fscore_support(G, P, average=avg, zero_division=0)
        out[f"{avg}_precision"], out[f"{avg}_recall"], out[f"{avg}_f1"] = round(float(p), 4), round(float(r), 4), round(float(f), 4)
    out["subset_accuracy"] = round(float(np.mean([set(g) == set(p) for g, p in zip(gold, pred)])), 4)
    per_label = precision_recall_fscore_support(G, P, average=None, zero_division=0, labels=range(len(labels)))
    out["per_label_f1"] = {lab: round(float(per_label[2][i]), 3) for i, lab in enumerate(labels) if per_label[3][i] > 0}
    return out


def rules_predict(texts: list[str]) -> list[dict]:
    """The pre-existing rule-based parser as a baseline (catalog ingredients are irrelevant here)."""
    empty = IngredientIndex()
    out = []
    for t in texts:
        q = parse_query(t, empty)
        time_ = q.max_time
        if "швидко" in q.preferences and time_ == 30 and extract_time(t) is None and "30" not in t:
            time_ = None  # the rule parser turns «швидко» into a 30-minute limit; not an explicit time
        out.append({"categories": q.categories, "diets": q.restriction_codes,
                    "prefs": [p for p in q.preferences if p in ds.PREFS], "time": time_, "servings": q.servings})
    return out


def evaluate_intent(model: dict, rows: list[dict]) -> dict:
    texts = [r["text"] for r in rows]
    ml = predict_labels(model, texts)
    for p, t in zip(ml, texts):
        p["time"], p["servings"] = extract_time(t), extract_servings(t)
    rules = rules_predict(texts)
    union = [{g: list(dict.fromkeys(r[g] + m[g])) for g in ds.GROUPS} | {"time": m["time"] or r["time"], "servings": m["servings"] or r["servings"]}
             for r, m in zip(rules, ml)]
    result = {"size": len(rows)}
    for name, preds in (("rules", rules), ("ml", ml), ("rules+ml", union)):
        res = {g: _group_metrics([r[g] for r in rows], [p[g] for p in preds], labels) for g, labels in ds.GROUPS.items()}
        res["time_accuracy"] = round(float(np.mean([p["time"] == r["time"] for p, r in zip(preds, rows)])), 4)
        res["servings_accuracy"] = round(float(np.mean([p["servings"] == r["servings"] for p, r in zip(preds, rows)])), 4)
        result[name] = res
    return result


# ---------------------------------------------------------------- ranking evaluation
def _production_scores(features: list[dict], model_scores: np.ndarray, top_n: int, blend: float) -> list[float]:
    """Mimics the pipeline: top-N by S (ties: shorter first) are re-ranked by the model and blended."""
    order = sorted(range(len(features)), key=lambda i: (features[i]["det_score"], -features[i]["total_time"]), reverse=True)
    top = order[:top_n]
    by_model = sorted(top, key=lambda i: -model_scores[i])
    rank = {i: pos + 1 for pos, i in enumerate(by_model)}
    n = len(top)
    scores = [-1e9 - i for i in range(len(features))]
    for i in top:
        s = 100 * features[i]["det_score"]
        scores[i] = (1 - blend) * s + blend * 100 * (1 - (rank[i] - 1) / n)
    return scores


def _baseline_scores(features: list[dict]) -> list[float]:
    return [f["det_score"] - 1e-4 * f["total_time"] for f in features]


def evaluate_ranker(models: dict, sessions) -> dict:
    subsets = {
        "all": sessions,
        "with_history": [s for s in sessions if s.features[0]["history_size"] > 0],
        "cold_start": [s for s in sessions if s.features[0]["history_size"] == 0],
    }
    out = {}
    for name, group in subsets.items():
        if not group:
            continue
        res = {"baseline": evaluate_rankings([(_baseline_scores(s.features), s.labels) for s in group])}
        for mname, model in models.items():
            res[mname] = evaluate_rankings([(list(model.predict(vectorize(s.features))), s.labels) for s in group])
        out[name] = res
    gbrt = models["gbrt"]
    out["production_top8"] = {
        "baseline": evaluate_rankings([(_baseline_scores(s.features), s.labels) for s in sessions]),
        "blend": evaluate_rankings([(_production_scores(s.features, gbrt.predict(vectorize(s.features)), PRODUCTION_TOP_N,
                                                        PRODUCTION_BLEND), s.labels) for s in sessions]),
    }
    return out


def evaluate_real(models: dict, sessions, seed: int) -> dict:
    """Held-out REAL users: the recipe the user rated next among 19 popularity-sampled recipes."""
    rng = random.Random(seed)
    res = {
        "random": evaluate_rankings([([rng.random() for _ in s.labels], s.labels) for s in sessions]),
        "popularity": evaluate_rankings([(s.popularity, s.labels) for s in sessions]),
    }
    for name, model in models.items():
        res[name] = evaluate_rankings([(list(model.predict(vectorize(s.features))), s.labels) for s in sessions])
    with_hist = [s for s in sessions if s.features[0]["history_size"] > 0]
    return {"all": res, "queries_with_history": len(with_hist)}


def _write_interactions_csv(sessions, path: Path) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["user", "session", "recipe_id", "grade", *FEATURE_NAMES])
        for s in sessions:
            for rid, f, g in zip(s.recipe_ids, s.features, s.labels):
                w.writerow([s.user, s.session, rid, int(g), *[round(f[n], 4) for n in FEATURE_NAMES]])


# ---------------------------------------------------------------- orchestration
def _split_users(sessions, seed: int, test_share: float = 0.2):
    rng = random.Random(seed)
    users = sorted({s.user for s in sessions}, key=str)
    rng.shuffle(users)
    test_users = set(users[: max(1, int(len(users) * test_share))])
    return [s for s in sessions if s.user not in test_users], [s for s in sessions if s.user in test_users], len(users), len(test_users)


def _xy(sessions):
    return vectorize([f for s in sessions for f in s.features]), np.array([g for s in sessions for g in s.labels])


def train_all(seed: int = 42, n_augmented: int | None = None, n_users: int | None = None, sessions_per_user: int = 4,
              output: Path | None = None, write_datasets: bool = True, log=print, quick: bool = False,
              use_foodcom: bool = True, foodcom_dir: Path | None = None, foodcom_users: int | None = None,
              n_jobs: int = -1) -> tuple[dict, dict]:
    """Full mode (default): larger datasets, 5-fold CV grid search for the classifier, grouped 4-fold CV grid
    search for the ranker, real Food.com users when the files are present (a few minutes).
    ``quick``: fixed hyper-parameters, small data (seconds; used by tests)."""
    started = time.monotonic()
    random.seed(seed)
    np.random.seed(seed)
    n_augmented = n_augmented or (2400 if quick else 6000)
    n_users = n_users or (200 if quick else 400)
    stages: dict[str, float] = {}

    # --- intent classifier
    t0 = time.monotonic()
    splits = ds.build_splits(seed, n_augmented)
    log(f"Intent dataset: train={len(splits['train'])} test_augmented={len(splits['test_augmented'])} "
        f"test_handwritten={len(splits['test_handwritten'])}")
    if not quick:
        log("Tuning the query classifier (5-fold CV grid search)…")
    intent = train_intent(splits["train"], seed, search=not quick, n_jobs=n_jobs, log=log)
    intent_metrics = {
        "dataset": {name: len(rows) for name, rows in splits.items()},
        "test_handwritten": evaluate_intent(intent, splits["test_handwritten"]),
        "test_augmented": evaluate_intent(intent, splits["test_augmented"]),
        "top_terms": {f"diets:{lab}": top_terms(intent, "diets", lab, 6) for lab in ds.DIETS},
        "tuning": intent.get("tuning", {}),
    }
    stages["intent"] = round(time.monotonic() - t0, 1)

    # --- ranking data: simulated users (+ real Food.com users)
    t0 = time.monotonic()
    sim = simulate(n_users=n_users, sessions_per_user=sessions_per_user, seed=seed)
    sim_train, sim_test, sim_users, sim_test_users = _split_users(sim, seed)
    log(f"Simulated ranking data: {len(sim)} sessions, {sum(len(s.labels) for s in sim)} rows; "
        f"train users={sim_users - sim_test_users}, test users={sim_test_users}")
    real, real_stats = [], {}
    if use_foodcom:
        from .foodcom import load_sessions

        real, real_stats = load_sessions(foodcom_dir, seed=seed, max_users=foodcom_users or (1500 if quick else 6000))
        if real:
            log(f"Food.com real data: {real_stats['ratings']} ratings, {real_stats['recipes']} recipes, "
                f"{real_stats['users_used']} users → {real_stats['sessions']} ranking queries")
        else:
            log("Food.com files not found — ranker uses simulated data only (see README: ml_data/foodcom/).")
    real_train, real_test, real_users, real_test_users = _split_users(real, seed) if real else ([], [], 0, 0)
    stages["data"] = round(time.monotonic() - t0, 1)

    # --- ranker: tune → fit
    t0 = time.monotonic()
    train_sessions = sim_train + real_train
    tuning = None
    params = None
    if not quick:
        log("Tuning the ranker (GroupKFold by user, grid search)…")
        tuning = tune_gbrt(train_sessions, seed, n_jobs=n_jobs, log=log)
        params = tuning["best_params"]
    X, y = _xy(train_sessions)
    gbrt = train_gbrt(X, y, seed, params)
    ridge = train_linear(X, y)
    Xs, ys = _xy(sim_train)
    gbrt_sim_only = train_gbrt(Xs, ys, seed, params) if real_train else None
    stages["ranker"] = round(time.monotonic() - t0, 1)
    log(f"Ranker trained on {len(y)} rows ({len(sim_train)} simulated + {len(real_train)} real queries)")

    models = {"gbrt": gbrt, "ridge": ridge}
    if gbrt_sim_only is not None:
        models["gbrt_sim_only"] = gbrt_sim_only
    ranker_metrics = {
        "dataset": {"sessions": len(sim), "rows": int(sum(len(s.labels) for s in sim)),
                    "train_sessions": len(sim_train), "test_sessions": len(sim_test),
                    "train_users": sim_users - sim_test_users, "test_users": sim_test_users,
                    "train_rows_total": int(len(y))},
        "params": params or DEFAULT_PARAMS,
        "tuning": tuning,
        "test": evaluate_ranker(models, sim_test),
        "feature_importances": feature_importances(gbrt),
        "production": {"top_n": PRODUCTION_TOP_N, "blend": PRODUCTION_BLEND},
    }
    if real:
        ranker_metrics["real"] = {
            "source": real_stats,
            "train_users": real_users - real_test_users, "test_users": real_test_users,
            "train_sessions": len(real_train), "test_sessions": len(real_test),
            "test": evaluate_real(models, real_test, seed),
        }

    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    fingerprint = hashlib.sha256(json.dumps([intent_metrics["test_handwritten"], ranker_metrics["test"]],
                                            sort_keys=True, default=str).encode()).hexdigest()[:8]
    import sklearn

    stages["total"] = round(time.monotonic() - started, 1)
    metrics = {
        "model_id": f"smartrecipe-ml-v{SCHEMA_VERSION}-{fingerprint}",
        "created_at": created,
        "seed": seed,
        "mode": "quick" if quick else "full",
        "sklearn": sklearn.__version__,
        "training_seconds": stages["total"],
        "stages_seconds": stages,
        "intent": intent_metrics,
        "ranker": ranker_metrics,
    }
    bundle = {
        "schema": SCHEMA_VERSION,
        "model_id": metrics["model_id"],
        "created_at": created,
        "sklearn": sklearn.__version__,
        "seed": seed,
        "intent": intent,
        "ranker": {"model": gbrt, "features": list(FEATURE_NAMES)},
        "metrics": metrics,
    }
    path = save_bundle(bundle, output)
    metrics_path = path.with_name(path.stem + ".metrics.json")
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    if write_datasets:
        ds.write_jsonl(splits["train"], GENERATED_DIR / "intent_train.jsonl")
        ds.write_jsonl(splits["test_augmented"], GENERATED_DIR / "intent_test_augmented.jsonl")
        ds.write_jsonl(splits["test_handwritten"], GENERATED_DIR / "intent_test_handwritten.jsonl")
        _write_interactions_csv(sim, GENERATED_DIR / "ranking_interactions.csv")
    log(f"Saved {path} ({metrics['model_id']}) in {metrics['training_seconds']} s")
    return bundle, metrics
