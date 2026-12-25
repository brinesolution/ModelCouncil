"""Clients for online models that people bring their own API key for.

``GeminiProvider`` speaks Google's format. ``OpenAIStyleProvider`` speaks the format that
most other services share, such as Groq, OpenRouter, Mistral and OpenAI.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from typing import Any

import httpx

from simulation.audit.logger import RunAuditSink
from simulation.audit.redaction import redact_sensitive_strings
from simulation.llm.base import (
    LLMJsonResponse,
    LLMUsage,
    LoopBoundHttpClient,
    ProviderAuditContext,
    emit_provider_event,
)
from simulation.llm.failures import daily_limit_reached
from simulation.llm.pacing import RequestPacer

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
# Google's output limit also covers the little thinking these models do first.
THINKING_ROOM = 1024
_BUSY = {429, 500, 502, 503, 504}
_TRIES = 3
_LONGEST_WAIT = 65.0


class OnlineProvider:
    """Sends requests in turn, waits when the service is busy, and never logs the key."""

    provider_id = ""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        pacer: RequestPacer | None = None,
        timeout_seconds: float = 90.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("The API key is empty.")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.pacer = pacer
        self._http = LoopBoundHttpClient(timeout_seconds=timeout_seconds, transport=transport)
        self._day_is_over: httpx.HTTPStatusError | None = None

    async def aclose(self) -> None:
        await self._http.aclose()

    def _endpoint(self) -> str:
        raise NotImplementedError

    def _headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _payload(self, system: str, user: str, max_tokens: int) -> dict[str, Any]:
        raise NotImplementedError

    def _text(self, body: dict) -> str:
        raise NotImplementedError

    def _usage(self, body: dict) -> LLMUsage:
        raise NotImplementedError

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 700,
        json_schema: dict[str, Any] | None = None,
        temperature: float | None = None,
        audit: RunAuditSink | None = None,
        audit_context: ProviderAuditContext | None = None,
    ) -> LLMJsonResponse:
        # The prompts name every field and the answers are checked afterwards. Many newer
        # models refuse a temperature.
        del json_schema, temperature
        endpoint = self._endpoint()

        def tell(event: str, **details: Any) -> None:
            emit_provider_event(
                audit,
                audit_context,
                event,
                {"provider": self.provider_id, "endpoint": endpoint, **details},
            )

        body, latency_ms = await self._post(
            endpoint, self._payload(system_prompt, user_prompt, max_tokens), tell
        )
        try:
            parsed = json.loads(self._text(body))
            if not isinstance(parsed, dict):
                raise TypeError("not an object")
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
            tell(
                "provider.http.response",
                status_code=200,
                body=self._safe(body),
                parsed_assistant_json=None,
                latency_ms=latency_ms,
                parse_error=type(exc).__name__,
            )
            raise ValueError("The model returned an invalid structured response.") from exc

        usage = self._usage(body)
        tell(
            "provider.http.response",
            status_code=200,
            body=self._safe(body),
            parsed_assistant_json=parsed,
            usage=usage,
            model=self.model,
            latency_ms=latency_ms,
        )
        return LLMJsonResponse(data=parsed, usage=usage, latency_ms=latency_ms, model=self.model)

    async def _post(
        self, endpoint: str, payload: dict, tell: Callable[..., None]
    ) -> tuple[Any, float]:
        for attempt in range(1, _TRIES + 1):
            self._stop_if_day_is_over()
            if self.pacer is not None:
                await asyncio.sleep(self.pacer.reserve())
                self._stop_if_day_is_over()  # another request may have found out
            tell("provider.http.request", method="POST", json=payload)
            started = time.perf_counter()
            try:
                response = await self._http.client().post(
                    endpoint, headers=self._headers(), json=payload
                )
                latency_ms = (time.perf_counter() - started) * 1000
                response.raise_for_status()
                return response.json(), latency_ms
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                tell(
                    "provider.http.error",
                    status_code=status,
                    body=self._safe(_body(exc.response)),
                    error_type=type(exc).__name__,
                )
                if daily_limit_reached(exc.response):
                    self._day_is_over = exc
                    raise
                if status not in _BUSY or attempt == _TRIES:
                    raise
                await asyncio.sleep(_wait_seconds(exc.response, attempt))
            except httpx.RequestError as exc:
                tell("provider.http.error", status_code=None, error_type=type(exc).__name__)
                raise
        raise AssertionError("unreachable")

    def _stop_if_day_is_over(self) -> None:
        if self._day_is_over is not None:
            raise self._day_is_over

    def _safe(self, value: object) -> object:
        return redact_sensitive_strings(value, (self.api_key,))


class GeminiProvider(OnlineProvider):
    provider_id = "gemini"

    def __init__(self, *, base_url: str = GEMINI_URL, **options: Any) -> None:
        super().__init__(base_url=base_url, **options)

    def _endpoint(self) -> str:
        return f"{self.base_url}/models/{self.model}:generateContent"

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self.api_key}

    def _payload(self, system: str, user: str, max_tokens: int) -> dict[str, Any]:
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": max_tokens + THINKING_ROOM,
            },
        }

    def _text(self, body: dict) -> str:
        parts = body["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts if not part.get("thought"))

    def _usage(self, body: dict) -> LLMUsage:
        counts = _section(body, "usageMetadata")
        return _counted(
            prompt=_number(counts, "promptTokenCount"),
            cached=_number(counts, "cachedContentTokenCount"),
            written=_number(counts, "candidatesTokenCount")
            + _number(counts, "thoughtsTokenCount"),
        )


class OpenAIStyleProvider(OnlineProvider):
    provider_id = "custom"

    def _endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    def _payload(self, system: str, user: str, max_tokens: int) -> dict[str, Any]:
        # No output limit: services disagree on its name, and thinking models would spend it.
        del max_tokens
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        }

    def _text(self, body: dict) -> str:
        return body["choices"][0]["message"]["content"]

    def _usage(self, body: dict) -> LLMUsage:
        counts = _section(body, "usage")
        return _counted(
            prompt=_number(counts, "prompt_tokens"),
            cached=_number(_section(counts, "prompt_tokens_details"), "cached_tokens"),
            written=_number(counts, "completion_tokens"),
        )


def _section(body: dict, name: str) -> dict:
    found = body.get(name)
    return found if isinstance(found, dict) else {}


def _number(counts: dict, name: str) -> int:
    return int(counts.get(name) or 0)


def _counted(*, prompt: int, cached: int, written: int) -> LLMUsage:
    return LLMUsage(
        prompt_tokens=prompt,
        prompt_cache_hit_tokens=cached,
        prompt_cache_miss_tokens=max(0, prompt - cached),
        completion_tokens=written,
        total_tokens=prompt + written,
    )


def _wait_seconds(response: httpx.Response, attempt: int) -> float:
    """Most services say how long to wait. Otherwise wait longer each time."""
    try:
        asked = response.headers.get("retry-after")
        if asked is None:
            details = response.json()["error"]["details"]
            asked = next(str(item["retryDelay"]) for item in details if "retryDelay" in item)
        return min(_LONGEST_WAIT, max(0.0, float(asked.rstrip("s"))) + 1.0)
    except (ValueError, KeyError, TypeError, StopIteration):
        return 2.0 * 3 ** (attempt - 1)


def _body(response: httpx.Response) -> object:
    try:
        return response.json()
    except ValueError:
        return response.text
