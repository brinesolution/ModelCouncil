"""Services that people add with their own key, with a stand-in for the service itself."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import simulations as routes
from backend.app.core.config import (
    CustomService,
    Settings,
    get_settings,
    resolve_gemini_api_key,
    resolve_custom_service,
)
from backend.app.main import app
from backend.app.schemas.simulation import SimulationPreviewRequest
from backend.app.services import added_providers, evaluation_service, llm_catalog
from backend.app.services.llm_provider_factory import resolve_llm_provider
from simulation.llm import pacing
from tests.backend.test_product_evaluation_api import payload
from tests.simulation.evaluation_fakes import FakeModel

client = TestClient(app)
MODELS = {"gemini": "gemini-3.5-flash-lite", "custom": "vendor/model"}
UNSET = CustomService("", "", "")


@pytest.fixture
def with_keys(monkeypatch):
    """Made-up keys, so real ones in .env are never read here."""
    service = CustomService("test-key", "https://ai.example.test/v1/chat/completions", MODELS["custom"])
    monkeypatch.setattr(added_providers, "resolve_gemini_api_key", lambda _: "test-key")
    monkeypatch.setattr(added_providers, "resolve_custom_service", lambda _: service)
    monkeypatch.setattr(added_providers, "_checks", {})
    monkeypatch.setattr(pacing, "_pacers", {})


def choose(settings=None, **changes):
    configured = get_settings().model_copy(update={"evaluation_mode": "auto", **(settings or {})})
    return evaluation_service.choose_evaluator(SimulationPreviewRequest(**payload(**changes)), configured)


def test_keys_are_read_from_the_file_each_time(tmp_path) -> None:
    file = tmp_path / ".env"
    settings = Settings(
        _env_file=None, ADDED_PROVIDERS_ENABLED=True, GEMINI_API_KEY="", CUSTOM_API_KEY="",
        CUSTOM_API_URL="", CUSTOM_API_MODEL="",
    )
    assert resolve_gemini_api_key(settings, env_file=file) == ""
    file.write_text("GEMINI_API_KEY=\n")
    assert resolve_gemini_api_key(settings, env_file=file) == ""
    assert len(resolve_custom_service(settings, env_file=file).missing) == 3
    file.write_text('GEMINI_API_KEY="AQ.pasted" \nCUSTOM_API_KEY=k\nCUSTOM_API_URL=https://x.test/v1\n')
    assert resolve_gemini_api_key(settings, env_file=file) == "AQ.pasted"
    assert resolve_custom_service(settings, env_file=file).missing == ["CUSTOM_API_MODEL"]
    off = settings.model_copy(update={"added_providers_enabled": False})
    assert resolve_gemini_api_key(off, env_file=file) == ""
    assert resolve_custom_service(off, env_file=file) == UNSET


@pytest.mark.parametrize("name", ["gemini", "custom"])
def test_an_added_service_is_used_only_when_it_is_picked(with_keys, monkeypatch, name) -> None:
    chosen = choose(model_source=name)
    assert (chosen.provider_id, chosen.model_id, chosen.provider.model) == (name, MODELS[name], MODELS[name])
    assert not chosen.settings.local and chosen.settings.panel_size == 160
    assert choose(model_source=name, respondents=40).settings.panel_size == 40
    # Adding a key changes nothing for runs that did not ask for it.
    assert choose() is None
    assert choose({"evaluation_mode": name}).provider_id == name
    monkeypatch.setattr(added_providers, "resolve_gemini_api_key", lambda _: "")
    monkeypatch.setattr(added_providers, "resolve_custom_service", lambda _: UNSET)
    assert choose(model_source=name) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("name, status, body, available, words", [
    ("gemini", 200, {}, True, "Ready"),
    ("gemini", 400, {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}, False, "refused the API key"),
    ("gemini", 404, {}, False, "GEMINI_MODEL"),
    ("custom", 200, {}, True, "Ready"),
    ("custom", 404, {}, True, "Ready"),
    ("custom", 401, {}, False, "CUSTOM_API_KEY"),
])
async def test_the_card_says_whether_the_key_works(with_keys, name, status, body, available, words) -> None:
    seen = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    for _ in range(2):
        card = await llm_catalog.discover_llm_provider(
            name, get_settings(), transport=httpx.MockTransport(answer)
        )
        assert card.available is available and words in card.status_message
        assert [model.id for model in card.models] == ([MODELS[name]] if available else [])
    assert len(seen) == 1 and seen[0].method == "GET"  # remembered for a minute
    assert "test-key" not in str(seen[0].url)


@pytest.mark.asyncio
async def test_the_card_says_what_is_missing(monkeypatch) -> None:
    async def problem(name):
        return await added_providers.added_problem(name, get_settings())

    assert "GEMINI_API_KEY" in await problem("gemini")
    assert "CUSTOM_API_KEY, CUSTOM_API_URL and CUSTOM_API_MODEL" in await problem("custom")
    monkeypatch.setattr(
        added_providers, "resolve_custom_service", lambda _: CustomService("k", "ai.example.test", "m")
    )
    assert "https://" in await problem("custom")


def test_deepseek_and_ollama_keep_their_places_in_the_list() -> None:
    names = [item["id"] for item in client.get("/api/v1/llm/providers").json()["providers"]]
    assert names == ["deepseek", "ollama", "gemini", "custom"]


@pytest.mark.parametrize("name", ["gemini", "custom"])
def test_a_normal_run_fits_into_one_free_minute(with_keys, monkeypatch, tmp_path, name) -> None:
    model, sent = FakeModel(), []

    async def service(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={})
        body = json.loads(request.content)
        system, user = (
            (body["systemInstruction"]["parts"][0]["text"], body["contents"][0]["parts"][0]["text"])
            if name == "gemini"
            else (message["content"] for message in body["messages"])
        )
        if "Prices: " in user:
            kind, people = "price", user.split("People:\n")[1].splitlines()
            data = {"r": [{"i": i, "b": [50, 40, 30, 20, 10]} for i in range(1, len(people) + 1)]}
        elif "People:\n" in user or "typical_price" in system:
            kind = "people" if "People:\n" in user else "product"
            data = (await model.generate_json(system_prompt=system, user_prompt=user)).data
        else:
            kind, data = "conversation", {"text": "not a usable conversation"}
        sent.append(kind)
        text = json.dumps(data)
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "choices": [{"message": {"content": text}}],
        })

    transport = httpx.MockTransport(service)
    build, check = added_providers.build_added_provider, added_providers.added_problem
    monkeypatch.setattr(evaluation_service, "build_added_provider", lambda *a: build(*a, transport=transport))
    monkeypatch.setattr(llm_catalog, "added_problem", lambda *a, **_: check(*a, transport=transport))
    monkeypatch.setattr(evaluation_service, "EVALUATION_STORE", tmp_path)
    assert routes.discover_llm_provider is llm_catalog.discover_llm_provider

    response = client.post("/api/v1/simulations/run", json=payload(
        model_source=name, dialogue_mode="balanced", price_test=True,
    ))
    assert response.status_code == 200, response.text
    body = response.json()
    evaluation = body["evaluation"]
    assert (evaluation["source"], evaluation["provider"], evaluation["model"]) == ("llm", name, MODELS[name])
    assert evaluation["direct_consumers"] == 160 and evaluation["estimated_cost_usd"] == 0
    assert body["price_curve"] is not None
    assert {kind: sent.count(kind) for kind in set(sent)} == {
        "product": 1, "people": 8, "price": 2, "conversation": 4,
    }
    assert len(sent) == 15


def test_a_run_without_the_key_is_refused() -> None:
    response = client.post("/api/v1/simulations/run", json=payload(model_source="gemini"))
    assert response.status_code == 503 and "GEMINI_API_KEY" in response.json()["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["gemini", "custom"])
async def test_full_live_can_use_an_added_service(with_keys, name) -> None:
    resolved = await resolve_llm_provider(
        name, MODELS[name], settings=get_settings(),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})),
    )
    assert (resolved.provider_id, resolved.model_id, resolved.kind) == (name, MODELS[name], "cloud")
    assert resolved.pricing.output_usd_per_million == 0
