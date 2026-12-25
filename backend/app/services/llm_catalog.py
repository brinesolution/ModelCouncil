from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, replace

import httpx

from backend.app.core.config import Settings, resolve_deepseek_api_key
from backend.app.services.added_providers import ADDED, LABELS, added_model, added_problem


@dataclass(frozen=True, slots=True)
class LLMModelDescriptor:
    id: str
    label: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    recommended: bool = False


@dataclass(frozen=True, slots=True)
class LLMProviderDescriptor:
    id: str
    label: str
    kind: str
    available: bool
    reachable: bool
    status_message: str
    models: tuple[LLMModelDescriptor, ...]
    # What is left on a paid account, when the service says.
    credit_usd: float | None = None


@dataclass(frozen=True, slots=True)
class LLMProviderCatalog:
    providers: tuple[LLMProviderDescriptor, ...]


def _deepseek_descriptor(settings: Settings, api_key: str) -> LLMProviderDescriptor:
    available = bool(settings.deepseek_live_enabled and api_key.strip())
    models = (
        (
            LLMModelDescriptor(
                id=settings.deepseek_model, label=settings.deepseek_model, recommended=True
            ),
        )
        if available
        else ()
    )
    return LLMProviderDescriptor(
        id="deepseek",
        label="DeepSeek",
        kind="cloud",
        available=available,
        reachable=available,
        status_message=(
            "Ready"
            if available
            else "No API key. Add DEEPSEEK_API_KEY to the .env file"
        ),
        models=models,
    )


_CREDIT_SECONDS = 30.0
_CNY_PER_USD = 7.1
_credit: tuple[float, str, float | None] | None = None


async def _deepseek_credit(
    settings: Settings, api_key: str, *, transport: httpx.AsyncBaseTransport | None
) -> float | None:
    """Credit left in dollars, or None when DeepSeek does not say in time."""
    global _credit
    now = time.monotonic()
    if _credit is not None and _credit[1] == api_key and now - _credit[0] < _CREDIT_SECONDS:
        return _credit[2]
    try:
        async with httpx.AsyncClient(timeout=3.0, transport=transport) as client:
            response = await client.get(
                f"{settings.deepseek_base_url.rstrip('/').removesuffix('/v1')}/user/balance",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            left = sum(
                float(item["total_balance"])
                / (1.0 if item["currency"] == "USD" else _CNY_PER_USD)
                for item in response.json()["balance_infos"]
            )
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return None
    _credit = (now, api_key, left)
    return left


def _only_embeds(model_id: str, details: dict) -> bool:
    """Embedding models are listed next to chat models but cannot answer questions."""
    family = str(details.get("family") or "").lower()
    return "embed" in model_id.lower() or "bert" in family


async def _ollama_descriptor(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None,
) -> LLMProviderDescriptor:
    try:
        async with httpx.AsyncClient(
            timeout=settings.ollama_discovery_timeout_seconds,
            transport=transport,
        ) as client:
            response = await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            response.raise_for_status()
            body = response.json()

        raw_models = body.get("models", []) if isinstance(body, dict) else []
        models: list[LLMModelDescriptor] = []
        if isinstance(raw_models, list):
            for item in raw_models:
                if not isinstance(item, dict):
                    continue
                model_id = item.get("name") or item.get("model")
                if not isinstance(model_id, str) or not model_id.strip():
                    continue
                details = item.get("details")
                if not isinstance(details, dict):
                    details = {}
                if _only_embeds(model_id, details):
                    continue
                size = item.get("size")
                models.append(
                    LLMModelDescriptor(
                        id=model_id.strip(),
                        label=model_id.strip(),
                        recommended=model_id.strip() == settings.ollama_evaluation_model,
                        size_bytes=int(size) if isinstance(size, (int, float)) else None,
                        parameter_size=(
                            str(details["parameter_size"])
                            if details.get("parameter_size") is not None
                            else None
                        ),
                        quantization=(
                            str(details["quantization_level"])
                            if details.get("quantization_level") is not None
                            else None
                        ),
                    )
                )
        ordered = tuple(sorted(models, key=lambda model: model.id.lower()))
        if not ordered:
            return LLMProviderDescriptor(
                id="ollama",
                label="Ollama Local",
                kind="local",
                available=False,
                reachable=True,
                status_message="Running, but it has no downloaded models yet",
                models=(),
            )
        return LLMProviderDescriptor(
            id="ollama",
            label="Ollama Local",
            kind="local",
            available=True,
            reachable=True,
            status_message=f"{len(ordered)} local model{'s' if len(ordered) != 1 else ''} detected",
            models=ordered,
        )
    except (httpx.HTTPError, ValueError, TypeError):
        return LLMProviderDescriptor(
            id="ollama",
            label="Ollama Local",
            kind="local",
            available=False,
            reachable=False,
            status_message="Not running, or not reachable",
            models=(),
        )


async def warm_ollama_model(
    model_id: str,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Loads a local model into memory. Asking with no prompt loads it and writes nothing."""
    async with httpx.AsyncClient(
        timeout=settings.ollama_request_timeout_seconds, transport=transport
    ) as client:
        response = await client.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/generate",
            json={
                "model": model_id,
                "keep_alive": "15m",
                # The same window as a real run, or Ollama would load the model again.
                "options": {"num_ctx": settings.ollama_context},
            },
        )
        response.raise_for_status()


async def _added_descriptor(
    provider_id: str, settings: Settings, *, transport: httpx.AsyncBaseTransport | None
) -> LLMProviderDescriptor:
    problem = await added_problem(provider_id, settings, transport=transport)
    model = added_model(provider_id, settings)
    return LLMProviderDescriptor(
        id=provider_id,
        label=LABELS[provider_id],
        kind="cloud",
        available=problem is None,
        reachable=problem is None,
        status_message=problem or "Ready",
        models=()
        if problem
        else (LLMModelDescriptor(id=model, label=model, recommended=True),),
    )


async def discover_llm_provider(
    provider_id: str,
    settings: Settings,
    *,
    deepseek_api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> LLMProviderDescriptor | None:
    resolved_key = (
        resolve_deepseek_api_key(settings)
        if deepseek_api_key is None
        else deepseek_api_key
    )
    if provider_id == "deepseek":
        return _deepseek_descriptor(settings, resolved_key)
    if provider_id == "ollama":
        return await _ollama_descriptor(settings, transport=transport)
    if provider_id in ADDED:
        return await _added_descriptor(provider_id, settings, transport=transport)
    return None


async def discover_llm_providers(
    settings: Settings,
    *,
    deepseek_api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> LLMProviderCatalog:
    resolved_key = (
        resolve_deepseek_api_key(settings)
        if deepseek_api_key is None
        else deepseek_api_key
    )
    deepseek = _deepseek_descriptor(settings, resolved_key)
    others = (
        _ollama_descriptor(settings, transport=transport),
        *(_added_descriptor(name, settings, transport=transport) for name in ADDED),
    )
    if not deepseek.available:
        return LLMProviderCatalog(providers=(deepseek, *await asyncio.gather(*others)))
    credit, *found = await asyncio.gather(
        _deepseek_credit(settings, resolved_key, transport=transport), *others
    )
    return LLMProviderCatalog(providers=(replace(deepseek, credit_usd=credit), *found))
