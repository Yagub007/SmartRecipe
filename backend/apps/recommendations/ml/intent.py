"""Ukrainian query-understanding classifier.

Model: per label group (meal **categories**, dietary **intents**, **preferences**) a pipeline of
TF-IDF = character n-grams (``char_wb``; robust to Ukrainian inflection and typos) ⊕ word uni/bi-grams,
followed by one-vs-rest logistic regression (multi-label). A label is predicted when its probability ≥
threshold (default 0.5). The n-gram range and C are tuned by 5-fold cross-validation in the full training run.

The classifier can only ADD constraints: the pipeline merges its output with the rule-based parser
by union, so a missed «без молочних» by one parser is still caught by the other; and dietary safety
itself is always decided by ``apps.catalog.dietary``.
"""
from __future__ import annotations

import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import MultiLabelBinarizer

from apps.catalog.normalization import normalize_name

from .dataset import GROUPS
from .extract import extract_servings, extract_time


def preprocess(text: str) -> str:
    # module-level function so the fitted vectorizer stays picklable
    return normalize_name(text)


def build_vectorizer(char_range: tuple[int, int] = (2, 5)) -> FeatureUnion:
    return FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=char_range, min_df=2, sublinear_tf=True,
                                 preprocessor=preprocess)),
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True,
                                 preprocessor=preprocess, token_pattern=r"(?u)\b\w[\wʼ-]*\b")),
    ])


def build_pipeline(seed: int, C: float = 8.0, char_range: tuple[int, int] = (2, 5)) -> Pipeline:
    return Pipeline([
        ("tfidf", build_vectorizer(char_range)),
        ("clf", OneVsRestClassifier(LogisticRegression(C=C, max_iter=3000, class_weight="balanced", random_state=seed))),
    ])


SEARCH_GRID = {
    "clf__estimator__C": [1.0, 2.0, 4.0, 8.0, 16.0, 32.0],
    "tfidf__char__ngram_range": [(2, 4), (2, 5), (1, 6)],
}


def train_intent(rows: list[dict], seed: int = 42, search: bool = False, cv: int = 5, n_jobs: int = -1,
                 log=lambda *a: None) -> dict:
    """One pipeline per label group. With ``search`` the TF-IDF n-gram range and the regularisation C are
    chosen by stratification-free K-fold cross-validation (micro-F1) on the training set only."""
    from sklearn.model_selection import GridSearchCV, KFold

    texts = [r["text"] for r in rows]
    heads, tuning = {}, {}
    for group, labels in GROUPS.items():
        Y = MultiLabelBinarizer(classes=labels).fit_transform([r[group] for r in rows])
        if search:
            gs = GridSearchCV(build_pipeline(seed), SEARCH_GRID, scoring="f1_micro", n_jobs=n_jobs, refit=True,
                              cv=KFold(cv, shuffle=True, random_state=seed))
            gs.fit(texts, Y)
            pipe = gs.best_estimator_
            res = gs.cv_results_
            tuning[group] = {
                "best_params": {k.split("__")[-1]: (list(v) if isinstance(v, tuple) else v) for k, v in gs.best_params_.items()},
                "best_cv_f1": round(float(gs.best_score_), 4),
                "configs": len(res["params"]),
                "folds": cv,
                "table": sorted(
                    [{"C": p["clf__estimator__C"], "char_ngrams": list(p["tfidf__char__ngram_range"]),
                      "cv_f1": round(float(m), 4), "std": round(float(sd), 4)}
                     for p, m, sd in zip(res["params"], res["mean_test_score"], res["std_test_score"])],
                    key=lambda r: -r["cv_f1"]),
            }
            log(f"  {group}: best {tuning[group]['best_params']} CV micro-F1={tuning[group]['best_cv_f1']}")
        else:
            pipe = build_pipeline(seed).fit(texts, Y)
        heads[group] = {"labels": list(labels), "pipeline": pipe}
    return {"heads": heads, "threshold": 0.5, "tuning": tuning}


def predict_proba(model: dict, texts: list[str]) -> dict[str, np.ndarray]:
    return {group: head["pipeline"].predict_proba(texts) for group, head in model["heads"].items()}


def predict_labels(model: dict, texts: list[str], threshold: float | None = None) -> list[dict[str, list[str]]]:
    threshold = model.get("threshold", 0.5) if threshold is None else threshold
    probs = predict_proba(model, texts)
    out: list[dict[str, list[str]]] = [{} for _ in texts]
    for group, P in probs.items():
        labels = model["heads"][group]["labels"]
        for i in range(len(texts)):
            out[i][group] = [labels[j] for j in np.argsort(-P[i]) if P[i, j] >= threshold]
    return out


def understand(model: dict, query: str, threshold: float | None = None) -> dict:
    """Full structured parse of one query, in the same JSON shape as ``llm.schemas.ParsedRequest``."""
    labels = predict_labels(model, [query], threshold)[0]
    return {
        "max_total_time_minutes": extract_time(query),
        "meal_categories": labels["categories"],
        "mentioned_ingredients": [],  # ingredients are resolved against the catalog by the rule parser
        "excluded_ingredients": [],
        "dietary_exclusions": labels["diets"],
        "servings": extract_servings(query),
        "preferences": labels["prefs"],
    }


def top_terms(model: dict, group: str, label: str, k: int = 8) -> list[str]:
    """Most indicative n-grams for one label (for the analytics screen / report)."""
    head = model["heads"][group]
    j = head["labels"].index(label)
    est = head["pipeline"].named_steps["clf"].estimators_[j]
    coef = getattr(est, "coef_", None)
    if coef is None:
        return []
    names = head["pipeline"].named_steps["tfidf"].get_feature_names_out()
    order = np.argsort(-coef[0])
    terms = []
    for idx in order:
        name = re.sub(r"^(char|word)__", "", names[idx]).strip()
        if len(name) >= 3 and name not in terms:
            terms.append(name)
        if len(terms) >= k:
            break
    return terms
