"""Provider abstraction for LLM calls. Providers return raw text; validation happens in client.py."""
from __future__ import annotations

from abc import ABC, abstractmethod


class LLMError(Exception):
    """Base class. ``status`` is a stable machine-readable code exposed to the API."""

    status = "error"
    user_message = "Сервіс ШІ тимчасово недоступний. Показано результати базового алгоритму."
    retryable = False


class LLMNotConfigured(LLMError):
    status = "not_configured"
    user_message = ("ШІ-модуль не налаштовано: на сервері немає ключа API. "
                    "Результати сформовано базовим алгоритмом SmartRecipe.")


class LLMTimeout(LLMError):
    status = "timeout"
    user_message = "ШІ-модуль не відповів вчасно. Показано результати базового алгоритму."
    retryable = True


class LLMProviderError(LLMError):
    status = "provider_error"
    retryable = True


class LLMAuthError(LLMError):
    status = "auth_error"
    user_message = "Помилка доступу до ШІ-сервісу. Показано результати базового алгоритму."


class LLMInvalidResponse(LLMError):
    status = "invalid_output"
    user_message = "ШІ повернув некоректну відповідь. Показано результати базового алгоритму."


class LLMProvider(ABC):
    name: str = "base"
    model: str = ""
    is_demo: bool = False

    @abstractmethod
    def complete_json(self, system: str, user: str, *, task: str) -> str:
        """Return the raw model output that should contain one JSON object."""
