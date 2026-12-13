"""Learning-to-rank model and ranking metrics.

Model: pointwise LTR with gradient-boosted regression trees (``sklearn.ensemble.GradientBoostingRegressor``,
squared loss) on graded relevance labels 0–3. A linear model (ridge regression) on the same features is
trained as a second, simpler learned baseline.

Explainability: for a tree ensemble the prediction decomposes exactly into a bias plus one contribution
per feature (Saabas path attribution): walking each tree from the root to the leaf, the change of the
node value at every split is credited to the split feature, so

    f(x) = bias + Σ_j contribution_j(x)          (exact, verified in tests)

These contributions drive the Ukrainian explanations (``explain.py``).
"""
from __future__ import annotations

import math

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge

from .features import FEATURE_LABELS, FEATURE_NAMES, vectorize


DEFAULT_PARAMS = {"n_estimators": 250, "max_depth": 3, "learning_rate": 0.05, "min_samples_leaf": 20}
SEARCH_GRID = {
    "n_estimators": [300, 600],
    "max_depth": [3, 5],
    "learning_rate": [0.05, 0.1],
    "min_samples_leaf": [20, 80],
}


def train_gbrt(X: np.ndarray, y: np.ndarray, seed: int = 42, params: dict | None = None) -> GradientBoostingRegressor:
    model = GradientBoostingRegressor(subsample=0.8, random_state=seed, **(params or DEFAULT_PARAMS))
    model.fit(X, y)
    return model


def _fold_score(params: dict, train_s, val_s, seed: int) -> float:
    """``train_s`` / ``val_s``: [(feature dicts, labels)] — plain data so worker processes need no Django."""
    X = vectorize([f for feats, _ in train_s for f in feats])
    y = np.array([g for _, labels in train_s for g in labels])
    model = train_gbrt(X, y, seed, params)
    res = evaluate_rankings([(list(model.predict(vectorize(feats))), labels) for feats, labels in val_s])
    return res.get("ndcg@5", 0.0)


def tune_gbrt(sessions, seed: int = 42, folds: int = 4, max_sessions: int = 3000, n_jobs: int = -1, log=lambda *a: None) -> dict:
    """Grid search with GroupKFold over USERS (no user in both the fitting and the validation part),
    scored by mean NDCG@5 of the validation queries. Runs the (config × fold) fits in parallel."""
    import itertools
    import random

    from joblib import Parallel, delayed
    from sklearn.model_selection import GroupKFold

    rng = random.Random(seed)
    sample = list(sessions)
    rng.shuffle(sample)
    sample = sample[:max_sessions]
    groups = [s.user if isinstance(s.user, str) else f"{type(s.user).__name__}:{s.user}" for s in sample]
    sample = [(s.features, s.labels) for s in sample]
    splits = list(GroupKFold(n_splits=folds).split(sample, groups=groups))
    configs = [dict(zip(SEARCH_GRID, values)) for values in itertools.product(*SEARCH_GRID.values())]
    jobs = [(ci, fi) for ci in range(len(configs)) for fi in range(len(splits))]
    scores = Parallel(n_jobs=n_jobs)(
        delayed(_fold_score)(configs[ci], [sample[i] for i in splits[fi][0]], [sample[i] for i in splits[fi][1]], seed)
        for ci, fi in jobs)
    per_config: dict[int, list[float]] = {}
    for (ci, _), sc in zip(jobs, scores):
        per_config.setdefault(ci, []).append(sc)
    table = sorted(({**configs[ci], "cv_ndcg@5": round(float(np.mean(v)), 4), "std": round(float(np.std(v)), 4)}
                    for ci, v in per_config.items()), key=lambda r: -r["cv_ndcg@5"])
    best = {k: table[0][k] for k in SEARCH_GRID}
    log(f"  ranker: best {best} CV NDCG@5={table[0]['cv_ndcg@5']} ({len(configs)} configs × {folds} folds, {len(sample)} sessions)")
    return {"best_params": best, "best_cv_ndcg@5": table[0]["cv_ndcg@5"], "configs": len(configs), "folds": folds,
            "sessions": len(sample), "table": table}


def train_linear(X: np.ndarray, y: np.ndarray) -> Ridge:
    model = Ridge(alpha=1.0)
    model.fit(X, y)
    return model


def contributions(model: GradientBoostingRegressor, x: np.ndarray) -> tuple[float, np.ndarray]:
    """Exact per-feature decomposition of one prediction: returns (bias, contributions[n_features])."""
    x = np.asarray(x, dtype=float).ravel()
    contrib = np.zeros(x.shape[0])
    bias = float(model.init_.predict(x.reshape(1, -1))[0])
    lr = model.learning_rate
    for est in model.estimators_[:, 0]:
        tree = est.tree_
        node = 0
        bias += lr * float(tree.value[0].ravel()[0])
        while tree.children_left[node] != -1:
            f = tree.feature[node]
            nxt = tree.children_left[node] if x[f] <= tree.threshold[node] else tree.children_right[node]
            contrib[f] += lr * (float(tree.value[nxt].ravel()[0]) - float(tree.value[node].ravel()[0]))
            node = nxt
    return bias, contrib


def score_rows(model, rows: list[dict[str, float]]) -> np.ndarray:
    if not rows:
        return np.zeros(0)
    return model.predict(vectorize(rows))


def feature_importances(model) -> list[dict]:
    imp = getattr(model, "feature_importances_", None)
    if imp is None:
        return []
    order = np.argsort(-imp)
    return [{"feature": FEATURE_NAMES[i], "label": FEATURE_LABELS[FEATURE_NAMES[i]], "importance": round(float(imp[i]), 4)}
            for i in order]


# ---------------------------------------------------------------- metrics
def dcg(gains: list[float], k: int) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(gains[:k]))


def ndcg_at_k(ranked_labels: list[float], all_labels: list[float], k: int) -> float:
    ideal = dcg(sorted(all_labels, reverse=True), k)
    return dcg(ranked_labels, k) / ideal if ideal > 0 else 0.0


def precision_at_k(ranked_labels: list[float], k: int, relevant: float = 2) -> float:
    top = ranked_labels[:k]
    return sum(1 for g in top if g >= relevant) / k if top else 0.0


def reciprocal_rank(ranked_labels: list[float], relevant: float = 3) -> float:
    for i, g in enumerate(ranked_labels):
        if g >= relevant:
            return 1.0 / (i + 1)
    return 0.0


def evaluate_rankings(groups: list[tuple[list[float], list[float]]], ks=(3, 5)) -> dict:
    """``groups``: [(scores, labels)] per query. Higher score = ranked higher; ties keep input order."""
    acc: dict[str, list[float]] = {}
    for scores, labels in groups:
        if max(labels, default=0) <= 0:
            continue
        order = sorted(range(len(scores)), key=lambda i: -scores[i])
        ranked = [labels[i] for i in order]
        for k in ks:
            acc.setdefault(f"ndcg@{k}", []).append(ndcg_at_k(ranked, labels, k))
            acc.setdefault(f"precision@{k}", []).append(precision_at_k(ranked, k))
        acc.setdefault("mrr", []).append(reciprocal_rank(ranked))
    out = {name: round(float(np.mean(vals)), 4) for name, vals in acc.items()}
    out["queries"] = len(acc.get("mrr", []))
    return out
