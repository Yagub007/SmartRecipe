"""Bounded-retry, cached, schema-validated LLM calls."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from typing import TypeVar

from django.conf import settings
from django.core.cache import cache
from pydantic import BaseModel, ValidationError

from .base import LLMError, LLMInvalidResponse, LLMProvider
from .prompts import REPAIR_MESSAGE

logger = logging.getLogger("apps.llm")
T = TypeVar("T", bound=BaseModel)


@dataclass
class CallMeta:
    cached: bool = False
    attempts: int = 0
    duration_ms: int = 0


def _extract_json(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object found")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("top-level JSON must be an object")
    return data


class LLMClient:
    def __init__(self, provider: LLMProvider, max_retries: int | None = None, cache_ttl: int | None = None):
        self.provider = provider
        self.max_retries = settings.LLM.get("MAX_RETRIES", 2) if max_retries is None else max_retries
        self.cache_ttl = settings.LLM.get("CACHE_TTL_SECONDS", 3600) if cache_ttl is None else cache_ttl

    def _cache_key(self, task: str, system: str, user: str) -> str:
        digest = hashlib.sha256(f"{self.provider.name}|{self.provider.model}|{task}|{system}|{user}".encode()).hexdigest()
        return f"llm:{digest}"

    def _call_with_retries(self, system: str, user: str, task: str, meta: CallMeta) -> str:
        last_exc: LLMError | None = None
        for attempt in range(self.max_retries + 1):
            meta.attempts += 1
            try:
                return self.provider.complete_json(system, user, task=task)
            except LLMError as exc:
                last_exc = exc
                logger.warning("LLM %s attempt %d failed: %s (%s)", task, attempt + 1, exc.status, type(exc).__name__)
                if not exc.retryable or attempt == self.max_retries:
                    raise
                time.sleep(min(0.5 * (2**attempt), 4.0))
        raise last_exc  # pragma: no cover

    def structured(self, task: str, system: str, payload: dict, schema: type[T]) -> tuple[T, CallMeta]:
        """Call the model, parse JSON, validate against ``schema``. One repair attempt on invalid output."""
        meta = CallMeta()
        started = time.monotonic()
        user = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        key = self._cache_key(task, system, user)
        cached = cache.get(key)
        if cached is not None:
            meta.cached = True
            return schema.model_validate(cached), meta

        raw = self._call_with_retries(system, user, task, meta)
        try:
            result = schema.model_validate(_extract_json(raw))
        except (ValueError, ValidationError) as first_error:
            logger.warning("LLM %s returned invalid output, asking for repair", task)
            repair_user = user + "\n\n" + REPAIR_MESSAGE.format(error=str(first_error)[:300])
            raw = self._call_with_retries(system, repair_user, task, meta)
            try:
                result = schema.model_validate(_extract_json(raw))
            except (ValueError, ValidationError) as exc:
                raise LLMInvalidResponse(str(exc)[:300]) from exc
        finally:
            meta.duration_ms = int((time.monotonic() - started) * 1000)
        if self.cache_ttl:
            cache.set(key, result.model_dump(), self.cache_ttl)
        return result, meta
