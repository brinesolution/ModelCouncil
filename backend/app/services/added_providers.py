"""Online services that people add with their own API key, next to DeepSeek and Ollama."""

from __future__ import annotations

import time

import httpx

from backend.app.core.config import Settings, resolve_gemini_api_key, resolve_custom_service
from simulation.conversation.render_pipeline import DialoguePricing
from simulation.evaluation.evaluator import PanelSettings
from simulation.llm.failures import describe_failure
from simulation.llm.online import GEMINI_URL, GeminiProvider, OnlineProvider, OpenAIStyleProvider
from simulation.llm.pacing import shared_pacer

ADDED = ("gemini", "custom")
LABELS = {"gemini": "Google Gemini", "custom": "Another service"}

# Free keys often allow about 15 requests a minute. A normal run is sized to fit into one:
# 1 for the product, 8 for the people, 2 for the price test and 4 for conversations.
PANEL_SIZE = 160
BATCH_SIZE = 20
PRICE_TEST_PEOPLE = 40
CONCURRENCY = 8
# These services have their own prices, so the project does not guess a cost.
NO_PRICES = DialoguePricing(0.0, 0.0, 0.0)
WRITING_LIMITS = {
    "concurrency": CONCURRENCY,
    "max_live_requests": 4,
    "cache_prime_requests": 0,
    "pricing": NO_PRICES,
}

_CHECK_SECONDS = 60.0
_checks: dict[tuple[str, str, str, str], tuple[float, str | None]] = {}


def _connection(provider_id: str, settings: Settings) -> tuple[str, str, str]:
    """The key, address and model name that are set now."""
    if provider_id == "gemini":
        return resolve_gemini_api_key(settings), GEMINI_URL, settings.gemini_model
    custom = resolve_custom_service(settings)
    return custom.api_key, custom.url.rstrip("/").removesuffix("/chat/completions"), custom.model


def added_model(provider_id: str, settings: Settings) -> str:
    return _connection(provider_id, settings)[2]


def build_added_provider(
    provider_id: str,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OnlineProvider | None:
    key, url, model = _connection(provider_id, settings)
    if not (key and url and model):
        return None
    gemini = provider_id == "gemini"
    per_minute = (
        settings.gemini_requests_per_minute if gemini else settings.custom_api_requests_per_minute
    )
    return (GeminiProvider if gemini else OpenAIStyleProvider)(
        api_key=key,
        base_url=url,
        model=model,
        pacer=shared_pacer(f"{url}:{model}", per_minute),
        transport=transport,
    )


def added_panel(respondents: int | None, price_test: bool) -> PanelSettings:
    return PanelSettings(
        panel_size=respondents or PANEL_SIZE,
        batch_size=BATCH_SIZE,
        concurrency=CONCURRENCY,
        price_test_people=PRICE_TEST_PEOPLE if price_test else 0,
    )


async def added_problem(
    provider_id: str, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
) -> str | None:
    """What still has to be fixed before this service can be used, or None when it is ready."""
    key, url, model = _connection(provider_id, settings)
    if provider_id == "gemini":
        if not key:
            return "No API key. Add GEMINI_API_KEY to the .env file"
        address, headers = f"{url}/models/{model}", {"x-goog-api-key": key}
    else:
        missing = resolve_custom_service(settings).missing
        if missing:
            names = " and ".join(filter(None, [", ".join(missing[:-1]), missing[-1]]))
            return f"Not set up. Add {names} to the .env file"
        if not url.startswith(("https://", "http://")):
            return "CUSTOM_API_URL in the .env file has to start with https://"
        address, headers = f"{url}/models", {"Authorization": f"Bearer {key}"}

    now, asked = time.monotonic(), (provider_id, key, url, model)
    if asked in _checks and now - _checks[asked][0] < _CHECK_SECONDS:
        return _checks[asked][1]
    problem = None
    try:
        # Looking up a model tests the key without using up a request.
        async with httpx.AsyncClient(timeout=5.0, transport=transport) as client:
            response = await client.get(address, headers=headers)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        # Not every service has this page, so only a refused key counts there.
        if provider_id == "gemini" or exc.response.status_code in (401, 403):
            problem = describe_failure(exc, provider_id).rstrip(".")
    except httpx.HTTPError as exc:
        return describe_failure(exc, provider_id).rstrip(".")  # may work again at once
    _checks.clear()
    _checks[asked] = (now, problem)
    return problem
