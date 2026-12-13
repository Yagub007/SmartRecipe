"""SmartRecipe's own ML models behind the same provider interface as an LLM.

``LLM_PROVIDER=local`` (default). Works offline, costs nothing, deterministic for a given model file.

* task ``parse`` → query classifier + time/servings extraction → ``ParsedRequest`` JSON;
* task ``rank``  → learning-to-rank over the candidates' feature vectors → ``RankingResponse`` JSON with
  explanations rendered from per-feature contributions. It never generates recipes.

The JSON then goes through exactly the same validation as LLM output (``client.py`` + ``pipeline.py``).
If the model file is missing or incompatible the provider raises ``MLModelNotTrained`` and the pipeline
falls back to the deterministic algorithm, saying so in ``llm.status`` / ``llm.message``.
"""
from __future__ import annotations

import json
import logging

from django.conf import settings

from .base import LLMError, LLMNotConfigured, LLMProvider

logger = logging.getLogger("apps.ml")


class MLModelNotTrained(LLMNotConfigured):
    user_message = ("Власні ML-моделі ще не натреновано (немає файлу моделі). "
                    "Результати сформовано базовим алгоритмом SmartRecipe.")


class MLModelError(LLMError):
    status = "model_error"
    user_message = "Помилка ML-моделі. Показано результати базового алгоритму."


class LocalMLProvider(LLMProvider):
    name = "local"
    kind = "ml"
    needs_features = True

    def __init__(self, bundle: dict | None = None):
        from ..ml.bundle import ModelUnavailable, load_bundle

        try:
            self.bundle = bundle or load_bundle()
        except ModelUnavailable as exc:
            raise MLModelNotTrained(exc.reason) from exc
        self.model = self.bundle["model_id"]
        self.rank_blend = float(settings.ML.get("RANK_BLEND", 0.5))
        self.threshold = float(settings.ML.get("INTENT_THRESHOLD", 0.5))

    def complete_json(self, system: str, user: str, *, task: str) -> str:
        try:
            payload = json.loads(user)
            if task == "parse":
                return json.dumps(self._parse(payload), ensure_ascii=False)
            if task == "rank":
                return json.dumps(self._rank(payload), ensure_ascii=False)
        except LLMError:
            raise
        except Exception as exc:  # a broken model must never break recommendations
            logger.exception("local ML %s failed", task)
            raise MLModelError(f"{type(exc).__name__}: {exc}") from exc
        raise MLModelError(f"unsupported task {task}")

    def _parse(self, payload: dict) -> dict:
        from ..ml.intent import understand

        return understand(self.bundle["intent"], payload.get("query", ""), self.threshold)

    def _rank(self, payload: dict) -> dict:
        from ..ml.explain import explain
        from ..ml.features import add_query_features, vectorize
        from ..ml.ranker import contributions

        model = self.bundle["ranker"]["model"]
        cands = [c for c in payload.get("candidates", []) if isinstance(c.get("features"), dict)]
        if not cands:
            return {"ranked": [], "generated": [], "summary": None}
        rows = add_query_features([dict(c["features"]) for c in cands])
        X = vectorize(rows)
        scores = model.predict(X)
        order = sorted(range(len(cands)), key=lambda i: (-scores[i], -rows[i]["det_score"]))
        time_limit = (payload.get("constraints") or {}).get("max_total_time_minutes")
        ranked = []
        for pos, i in enumerate(order):
            c = cands[i]
            _, contrib = contributions(model, X[i])
            reason, factors = explain(rows[i], contrib, {
                "matched": c.get("contains_requested") or [],
                "category_label": c.get("category_label") or "",
                "time_limit": c.get("time_limit") or time_limit,
                "total_time": c.get("total_time"),
            })
            ranked.append({"recipe_id": c["id"], "rank": pos + 1, "reason": reason, "adaptation_tips": None,
                           "model_score": round(float(scores[i]), 3), "factors": factors})
        summary = ("Порядок сформовано власною ML-моделлю SmartRecipe (градієнтний бустинг) з урахуванням "
                   "вашого запиту, продуктів та історії. Дієтичні обмеження перевірено окремим детермінованим фільтром.")
        return {"ranked": ranked, "generated": [], "summary": summary}
