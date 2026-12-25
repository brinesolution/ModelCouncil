from __future__ import annotations

import json
import time
from typing import Any

import httpx

from simulation.audit.logger import RunAuditSink
from simulation.llm.base import (
    LLMJsonResponse,
    LLMUsage,
    LoopBoundHttpClient,
    ProviderAuditContext,
    emit_provider_event,
)


# How a model that thinks out loud goes on after it has already given its answer.
_SECOND_THOUGHTS = ("</think>", "\nWait", "\nOkay", "\nLet me", "\nBut ", "\nAlso", "\nHmm")


class OllamaProvider:
    def __init__(
        self,
        *,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 120.0,
        context_window: int = 2048,
        think: bool = False,
        transport: httpx.AsyncBaseTransport | None = None,
        keep_alive: str = "15m",
    ) -> None:
        if not model.strip():
            raise ValueError("Ollama model is empty.")
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        if context_window < 512:
            raise ValueError("Ollama context window must be at least 512 tokens.")
        self.timeout_seconds = timeout_seconds
        self.context_window = context_window
        self.think = think
        # Loading a model takes several seconds, so it stays in memory between runs.
        self.keep_alive = keep_alive
        self._thinks_aloud = False
        self.transport = transport
        self._http = LoopBoundHttpClient(timeout_seconds=timeout_seconds, transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 700,
        temperature: float | None = None,
        begin: str = "",
    ) -> LLMJsonResponse:
        """Plain text under ``data["text"]``. JSON costs a local model twice the tokens.

        ``begin`` is how a proper answer starts. Some models think out loud first, even
        with thinking turned off, and never get to the answer. Once a model does that,
        its answers are started for it.
        """

        async def ask(start: str) -> LLMJsonResponse:
            return await self._chat(
                system_prompt, user_prompt, max_tokens, None, temperature, None, None,
                as_text=True, begin=start,
            )

        if not self._thinks_aloud:
            response = await ask("")
            opening = response.data["text"].lstrip(" *#`\"'\n").lower()
            if opening.startswith(begin.strip(" :=")):
                return response
            self._thinks_aloud = True
        response = await ask(begin)
        response.data["text"] = begin + response.data["text"]
        return response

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
        return await self._chat(
            system_prompt, user_prompt, max_tokens, json_schema, temperature, audit, audit_context
        )

    async def _chat(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
        json_schema: dict[str, Any] | None,
        temperature: float | None,
        audit: RunAuditSink | None,
        audit_context: ProviderAuditContext | None,
        *,
        as_text: bool = False,
        begin: str = "",
    ) -> LLMJsonResponse:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
                *([{"role": "assistant", "content": begin}] if begin else []),
            ],
            "stream": False,
            # Reasoning models otherwise spend the whole output budget thinking and
            # return an empty message.
            "think": self.think,
            **({} if as_text else {"format": json_schema or "json"}),
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": 0.65 if temperature is None else temperature,
                "num_predict": max_tokens,
                "num_ctx": self.context_window,
                **({"stop": list(_SECOND_THOUGHTS)} if begin else {}),
            },
        }
        endpoint = f"{self.base_url}/api/chat"
        emit_provider_event(
            audit,
            audit_context,
            "provider.http.request",
            {
                "provider": "ollama",
                "method": "POST",
                "endpoint": endpoint,
                "headers": {"Content-Type": "application/json"},
                "json": payload,
            },
        )

        started = time.perf_counter()
        response: httpx.Response | None = None
        try:
            response = await self._http.client().post(endpoint, json=payload)
            latency_ms = (time.perf_counter() - started) * 1000
            response.raise_for_status()
            body = response.json()
        except httpx.HTTPStatusError as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            emit_provider_event(
                audit,
                audit_context,
                "provider.http.error",
                {
                    "provider": "ollama",
                    "endpoint": endpoint,
                    "status_code": exc.response.status_code,
                    "body": _response_body(exc.response),
                    "latency_ms": latency_ms,
                    "error_type": type(exc).__name__,
                },
            )
            raise
        except httpx.RequestError as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            emit_provider_event(
                audit,
                audit_context,
                "provider.http.error",
                {
                    "provider": "ollama",
                    "endpoint": endpoint,
                    "status_code": None,
                    "latency_ms": latency_ms,
                    "error_type": type(exc).__name__,
                },
            )
            raise
        except (ValueError, json.JSONDecodeError) as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            emit_provider_event(
                audit,
                audit_context,
                "provider.http.error",
                {
                    "provider": "ollama",
                    "endpoint": endpoint,
                    "status_code": response.status_code if response is not None else None,
                    "body": _response_body(response) if response is not None else None,
                    "latency_ms": latency_ms,
                    "error_type": type(exc).__name__,
                    "stage": "response_json",
                },
            )
            raise

        try:
            content = body["message"]["content"]
            parsed = {"text": str(content)} if as_text else json.loads(content)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            emit_provider_event(
                audit,
                audit_context,
                "provider.http.response",
                {
                    "provider": "ollama",
                    "status_code": response.status_code,
                    "body": body,
                    "parsed_assistant_json": None,
                    "latency_ms": latency_ms,
                    "parse_error": type(exc).__name__,
                },
            )
            raise ValueError("Ollama returned an invalid structured response.") from exc

        if not isinstance(parsed, dict):
            emit_provider_event(
                audit,
                audit_context,
                "provider.http.response",
                {
                    "provider": "ollama",
                    "status_code": response.status_code,
                    "body": body,
                    "parsed_assistant_json": parsed,
                    "latency_ms": latency_ms,
                    "parse_error": "non_object_json",
                },
            )
            raise ValueError("Ollama structured response must be a JSON object.")

        prompt_tokens = int(body.get("prompt_eval_count", 0) or 0)
        completion_tokens = int(body.get("eval_count", 0) or 0)
        usage = LLMUsage(
            prompt_tokens=prompt_tokens,
            prompt_cache_hit_tokens=0,
            prompt_cache_miss_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        )
        response_model = str(body.get("model", self.model))
        emit_provider_event(
            audit,
            audit_context,
            "provider.http.response",
            {
                "provider": "ollama",
                "status_code": response.status_code,
                "body": body,
                "parsed_assistant_json": parsed,
                "usage": usage,
                "model": response_model,
                "latency_ms": latency_ms,
            },
        )
        return LLMJsonResponse(
            data=parsed,
            usage=usage,
            latency_ms=latency_ms,
            model=response_model,
        )


def _response_body(response: httpx.Response) -> object:
    try:
        return response.json()
    except Exception:
        return response.text
