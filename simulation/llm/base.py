from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from simulation.audit.logger import RunAuditSink


@dataclass(frozen=True, slots=True)
class LLMUsage:
    prompt_tokens: int = 0
    prompt_cache_hit_tokens: int = 0
    prompt_cache_miss_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True, slots=True)
class ProviderAuditContext:
    round_index: int | None = None
    conversation_id: str | None = None
    agent_ids: tuple[int, ...] = ()
    provider_request_id: str | None = None


@dataclass(frozen=True, slots=True)
class LLMJsonResponse:
    data: dict[str, Any]
    usage: LLMUsage
    latency_ms: float
    model: str


class LLMProvider(Protocol):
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
    ) -> LLMJsonResponse: ...


class LoopBoundHttpClient:
    """One pooled HTTP client per event loop, so calls in a run share connections."""

    def __init__(
        self,
        *,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def client(self) -> httpx.AsyncClient:
        loop = asyncio.get_running_loop()
        if self._client is None or self._client.is_closed or self._loop is not loop:
            self._client = httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=64),
            )
            self._loop = loop
        return self._client

    async def aclose(self) -> None:
        client, loop = self._client, self._loop
        self._client = None
        self._loop = None
        if client is not None and loop is asyncio.get_running_loop():
            await client.aclose()


async def close_provider(provider: object | None) -> None:
    close = getattr(provider, "aclose", None)
    if close is not None:
        await close()


def emit_provider_event(
    audit: RunAuditSink | None,
    audit_context: ProviderAuditContext | None,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    if audit is None:
        return
    context = audit_context or ProviderAuditContext()
    audit.emit(
        event_type,
        payload,
        round_index=context.round_index,
        conversation_id=context.conversation_id,
        agent_ids=context.agent_ids or None,
        provider_request_id=context.provider_request_id,
    )
