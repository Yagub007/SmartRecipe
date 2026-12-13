from __future__ import annotations

from django.conf import settings

from .base import LLMNotConfigured, LLMProvider


def get_provider() -> LLMProvider:
    """Build the configured provider or raise LLMNotConfigured."""
    cfg = settings.LLM
    provider = (cfg.get("PROVIDER") or "none").lower()
    if provider == "local":
        from .local_provider import LocalMLProvider

        return LocalMLProvider()
    if provider == "openai":
        from .openai_provider import OpenAIProvider

        return OpenAIProvider(
            api_key=cfg.get("OPENAI_API_KEY", ""),
            model=cfg.get("OPENAI_MODEL", "gpt-4o-mini"),
            timeout=float(cfg.get("TIMEOUT_SECONDS", 25)),
            base_url=cfg.get("OPENAI_BASE_URL"),
        )
    if provider == "mock":
        from .mock_provider import MockProvider

        return MockProvider()
    raise LLMNotConfigured(f"LLM provider '{provider}' is disabled")


def describe_configuration() -> dict:
    """Configuration status for the app (no network call, never exposes secrets)."""
    cfg = settings.LLM
    provider = (cfg.get("PROVIDER") or "none").lower()
    if provider == "local":
        from ..ml.bundle import describe

        info = describe()
        if info["available"]:
            return {"status": "ready", "provider": "local", "model": info["model_id"],
                    "message": "Працюють власні ML-моделі SmartRecipe (офлайн, без зовнішніх API)."}
        return {"status": "not_configured", "provider": "local", "model": None,
                "message": "ML-моделі ще не натреновано (python manage.py train_models). Працює базовий алгоритм."}
    if provider == "openai":
        if cfg.get("OPENAI_API_KEY"):
            return {"status": "ready", "provider": "openai", "model": cfg.get("OPENAI_MODEL"),
                    "message": "ШІ-ранжування увімкнено."}
        return {"status": "not_configured", "provider": "openai", "model": cfg.get("OPENAI_MODEL"),
                "message": "ШІ не налаштовано: на сервері немає ключа API. Працює базовий алгоритм."}
    if provider == "mock":
        return {"status": "demo", "provider": "mock", "model": "offline-demo",
                "message": "Демо-режим: офлайн-заглушка замість реальної моделі ШІ."}
    return {"status": "disabled", "provider": None, "model": None,
            "message": "ШІ вимкнено на сервері. Працює базовий алгоритм."}
