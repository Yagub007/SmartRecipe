"""Versioned model artifact: one joblib file with both models, metadata and evaluation metrics.

File: ``settings.ML["MODEL_PATH"]`` (default ``backend/ml_artifacts/smartrecipe_ml_v2.joblib``).
``SCHEMA_VERSION`` changes whenever the feature set or bundle layout changes; a file with another
schema (or a different scikit-learn major.minor) is refused and the app falls back to the deterministic
algorithm until ``python manage.py train_models`` is run again.

Only load artifacts produced by your own ``train_models`` run: joblib files are pickles.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from django.conf import settings

from .features import FEATURE_NAMES

logger = logging.getLogger("apps.ml")
SCHEMA_VERSION = 2
_lock = threading.Lock()
_cache: dict[str, tuple[float, dict]] = {}


class ModelUnavailable(Exception):
    def __init__(self, reason: str, code: str = "missing"):
        super().__init__(reason)
        self.reason = reason
        self.code = code


def model_path() -> Path:
    return Path(settings.ML["MODEL_PATH"])


def save_bundle(bundle: dict, path: Path | None = None) -> Path:
    import joblib

    path = Path(path or model_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    joblib.dump(bundle, tmp, compress=3)
    tmp.replace(path)  # atomic: a running server never reads a half-written file
    clear_cache()
    return path


def _sk_minor(version: str) -> str:
    return ".".join(version.split(".")[:2])


def load_bundle(path: Path | None = None) -> dict:
    """Load (and cache by mtime) the model bundle, or raise ModelUnavailable."""
    path = Path(path or model_path())
    try:
        mtime = path.stat().st_mtime
    except FileNotFoundError:
        raise ModelUnavailable(f"model file not found: {path.name}", "missing") from None
    key = str(path)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == mtime:
            return hit[1]
        try:
            import joblib
            import sklearn

            bundle = joblib.load(path)
        except Exception as exc:  # corrupt file, missing library…
            logger.warning("ML bundle %s could not be loaded: %s", path, exc)
            raise ModelUnavailable(f"model file is unreadable: {type(exc).__name__}", "invalid") from exc
        if not isinstance(bundle, dict) or bundle.get("schema") != SCHEMA_VERSION:
            raise ModelUnavailable("model schema version mismatch — retrain", "invalid")
        if bundle.get("ranker", {}).get("features") != FEATURE_NAMES:
            raise ModelUnavailable("ranker feature set changed — retrain", "invalid")
        if _sk_minor(bundle.get("sklearn", "")) != _sk_minor(sklearn.__version__):
            raise ModelUnavailable(f"trained with scikit-learn {bundle.get('sklearn')} — retrain", "invalid")
        _cache[key] = (mtime, bundle)
        return bundle


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def describe() -> dict:
    """Status for the API (never raises)."""
    try:
        b = load_bundle()
    except ModelUnavailable as exc:
        return {"available": False, "reason": exc.reason, "code": exc.code, "path": model_path().name}
    return {"available": True, "model_id": b["model_id"], "created_at": b["created_at"], "path": model_path().name}
