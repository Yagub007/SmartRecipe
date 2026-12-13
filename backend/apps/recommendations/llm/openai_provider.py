from __future__ import annotations

import logging

from .base import LLMAuthError, LLMInvalidResponse, LLMNotConfigured, LLMProvider, LLMProviderError, LLMTimeout

logger = logging.getLogger("apps.llm")


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str, timeout: float, base_url: str | None = None):
        if not api_key:
            raise LLMNotConfigured("OPENAI_API_KEY is not set")
        import openai

        self._openai = openai
        # Retries are handled by our client wrapper (bounded, logged), so disable SDK retries.
        self._client = openai.OpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0)
        self.model = model

    def complete_json(self, system: str, user: str, *, task: str) -> str:
        oa = self._openai
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_object"},
            )
        except oa.APITimeoutError as exc:
            raise LLMTimeout(str(exc)) from exc
        except oa.AuthenticationError as exc:
            raise LLMAuthError("authentication failed") from exc
        except oa.PermissionDeniedError as exc:
            raise LLMAuthError("permission denied") from exc
        except oa.BadRequestError as exc:
            raise LLMProviderError(f"bad request: {exc}") from exc
        except (oa.RateLimitError, oa.APIConnectionError, oa.InternalServerError) as exc:
            err = LLMProviderError(type(exc).__name__)
            raise err from exc
        except oa.APIStatusError as exc:
            raise LLMProviderError(f"status {exc.status_code}") from exc
        if not resp.choices:
            raise LLMInvalidResponse("empty choices")
        content = resp.choices[0].message.content
        if not content:
            raise LLMInvalidResponse("empty content")
        return content
