import threading
import time
from concurrent.futures.process import BrokenProcessPool

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import simulations as routes
from backend.app.core.config import Settings, get_settings
from backend.app.main import app
from backend.app.schemas.simulation import FullLiveSimulationRequest, SimulationPreviewRequest
from backend.app.services import (
    evaluation_service,
    llm_catalog,
    run_progress,
    simulation_service,
)
from backend.app.services.llm_catalog import LLMModelDescriptor, LLMProviderDescriptor
from simulation.engine import SimulationConfig
from simulation.evaluation.evaluator import PanelSettings
from tests.backend.test_product_evaluation_api import payload
from tests.simulation.evaluation_fakes import FakeModel

client = TestClient(app)
LIVE = {"deepseek_live_enabled": True, "deepseek_api_key": "test-key"}


def choose(settings=None, **changes):
    request = SimulationPreviewRequest(**payload(**changes))
    configured = get_settings().model_copy(update={"evaluation_mode": "auto", **LIVE, **(settings or {})})
    return evaluation_service.choose_evaluator(request, configured)


def test_the_request_decides_which_model_judges_the_product() -> None:
    assert choose().provider_id == "deepseek"
    assert choose(model_source="rules") is None
    local = choose(model_source="ollama", model_id="qwen3:4b", respondents=64)
    assert (local.provider_id, local.model_id) == ("ollama", "qwen3:4b")
    assert local.settings.local and local.settings.panel_size == 64
    assert local.settings.price_test_people > 0
    assert choose(model_source="ollama").model_id == get_settings().ollama_evaluation_model
    # An explicit choice wins over the server default, which only fills in "auto".
    assert choose({"evaluation_mode": "rules"}, model_source="deepseek").provider_id == "deepseek"
    assert choose({"evaluation_mode": "rules"}) is None
    assert choose(price_test=False).settings.price_test_people == 0


def test_full_live_obeys_a_rules_only_server() -> None:
    request = FullLiveSimulationRequest(
        **payload(dialogue_mode="full_live"), full_live_confirmed=True, llm_provider="ollama", llm_model="m"
    )
    rules = get_settings().model_copy(update={"evaluation_mode": "rules"})
    assert evaluation_service.choose_evaluator(request, rules) is None


@pytest.mark.parametrize("available, models, expected", [
    (False, (), "not reachable"),
    (True, (LLMModelDescriptor("other", "other"),), "not installed"),
])
def test_a_missing_model_is_refused_instead_of_replaced_by_rules(monkeypatch, available, models, expected) -> None:
    async def discover(*_):
        return LLMProviderDescriptor("ollama", "Ollama", "local", available, available, "Ollama is not reachable", models)

    monkeypatch.setattr(routes, "discover_llm_provider", discover)
    response = client.post("/api/v1/simulations/run", json=payload(model_source="ollama", model_id="qwen3:8b"))
    assert response.status_code == 503 and expected in response.json()["detail"]


def test_population_preview_shows_the_people_a_run_will_ask() -> None:
    body = payload(audience={"age_min": 60, "places": [3]}, rounds=2)
    preview = client.post("/api/v1/simulations/population", json=body).json()
    run = client.post("/api/v1/simulations/run", json=body).json()
    assert preview["size"] == 250 and min(preview["ages"]) >= 60
    assert 0.05 < preview["adult_share"] < 0.35
    assert preview["ages"] == run["people"]["ages"] and preview["groupings"] == run["people"]["groupings"]
    assert run["audience"]["description"] == ["ages 60 and over", "small towns"]
    assert run["audience"]["adult_share"] == preview["adult_share"]


@pytest.mark.parametrize("change", [
    {"audience": {"age_min": 50, "age_max": 30}}, {"audience": {"work": ["pilot"]}},
    {"respondents": 3}, {"model_source": "gpt"}, {"run_id": "../../x"}, {"rival": {"name": ""}},
])
def test_unusable_choices_are_refused(change) -> None:
    assert client.post("/api/v1/simulations/run", json=payload(**change)).status_code == 422


def test_too_narrow_an_audience_explains_itself() -> None:
    body = payload(audience={"age_min": 60, "work": ["student"]})
    for path in ("population", "run"):
        response = client.post(f"/api/v1/simulations/{path}", json=body)
        assert response.status_code == 422 and "Widen the audience" in response.json()["detail"]


def test_a_run_reports_progress_and_can_be_stopped(monkeypatch, tmp_path) -> None:
    class SlowModel(FakeModel):
        async def generate_json(self, **kwargs):
            import asyncio
            await asyncio.sleep(0.5 if "People:\n" in kwargs["user_prompt"] else 0)
            return await super().generate_json(**kwargs)

    model = SlowModel()
    evaluator = evaluation_service.Evaluator(model, "deepseek", "fake", PanelSettings(100, 8, 1))
    monkeypatch.setattr(evaluation_service, "choose_evaluator", lambda *_: evaluator)
    monkeypatch.setattr(evaluation_service, "EVALUATION_STORE", tmp_path)
    run_id, answers = "test-run-0001", []
    thread = threading.Thread(target=lambda: answers.append(
        client.post("/api/v1/simulations/run", json=payload(run_id=run_id))
    ))
    thread.start()
    seen = None
    for _ in range(100):
        response = client.get(f"/api/v1/simulations/progress/{run_id}")
        if response.status_code == 200 and response.json()["stage"] == "asking" and response.json()["done"]:
            seen = response.json()
            break
        time.sleep(0.05)
    assert seen and seen["total"] == 100
    assert client.post(f"/api/v1/simulations/progress/{run_id}/cancel").status_code == 204
    thread.join(timeout=10)
    assert not thread.is_alive() and answers[0].status_code == 499
    assert model.closed and run_progress.find(run_id) is None
    assert client.get(f"/api/v1/simulations/progress/{run_id}").status_code == 404


def test_new_analysis_reaches_the_response(monkeypatch, tmp_path) -> None:
    evaluator = evaluation_service.Evaluator(FakeModel(), "deepseek", "fake", PanelSettings(200, 16, 8))
    monkeypatch.setattr(evaluation_service, "choose_evaluator", lambda *_: evaluator)
    monkeypatch.setattr(evaluation_service, "EVALUATION_STORE", tmp_path)
    settings = get_settings().model_copy(update={"uncertainty_runs": 1})
    monkeypatch.setattr(simulation_service, "get_settings", lambda: settings)
    try:
        body = client.post("/api/v1/simulations/run", json=payload(
            rival={"name": "SteamKing", "price": 700}, advert_timing="burst", word_of_mouth="lively"
        )).json()
    finally:
        evaluation_service.shutdown_workers()
    assert body["rival"] == {"name": "SteamKing", "price": 700}
    assert body["market"]["advert_timing"] == "burst"
    assert body["drivers"][0]["name"] == "Family"
    assert {item["key"] for item in body["what_if"]["scenarios"]} >= {"no_talk", "more_adverts", "no_reviews"}
    assert len(body["people"]["asked"]) == 200 and len(body["people"]["first_intents"]) == 250
    assert any(segment["difference"] == "above" for segment in body["segments"])


def test_workers_fit_the_free_memory_and_a_crash_is_tried_again(monkeypatch) -> None:
    gigabyte = 1024**3
    settings = get_settings().model_copy(update={"workers": 0})
    monkeypatch.setattr(evaluation_service, "get_settings", lambda: settings)
    monkeypatch.setattr(evaluation_service.os, "cpu_count", lambda: 32)
    counts = []
    for free in (16 * gigabyte, 2 * gigabyte, gigabyte // 2, None):
        monkeypatch.setattr(evaluation_service, "free_memory_bytes", lambda value=free: value)
        counts.append(evaluation_service._workers())
    assert counts == [8, 4, 1, 8]

    started = []

    class Crashed:
        def result(self, timeout):
            raise BrokenProcessPool("out of memory")

    class Pool:
        def __init__(self, max_workers, **_):
            started.append(max_workers)

        def submit(self, *_):
            return Crashed()

        def shutdown(self, **_):
            pass

    monkeypatch.setattr(evaluation_service, "_pool", None)
    monkeypatch.setattr(evaluation_service, "ProcessPoolExecutor", Pool)
    repeats = evaluation_service.RepeatRuns(
        product=None, population=[], config=SimulationConfig(), evaluation=None, market=None, count=2
    )
    assert repeats.finish(result=None) is None
    assert started == [8, 1]


def test_extra_processes_do_not_reserve_memory_for_every_processor_thread() -> None:
    from threadpoolctl import threadpool_info

    evaluation_service.shutdown_workers()
    try:
        pool = evaluation_service._executor(1)
        assert pool.submit(evaluation_service._ready).result(timeout=60)
        libraries = [
            item for item in pool.submit(threadpool_info).result(timeout=60)
            if item["internal_api"] == "openblas"
        ]
    finally:
        evaluation_service.shutdown_workers()
    assert all(item["num_threads"] == 1 for item in libraries)


class Refused(FakeModel):
    """A provider that answers every call with one HTTP error."""

    def __init__(self, status: int) -> None:
        super().__init__()
        self.status = status

    async def generate_json(self, **_):
        self.calls += 1
        request = httpx.Request("POST", "https://example.test/chat")
        response = httpx.Response(self.status, request=request, text="secret provider text")
        raise httpx.HTTPStatusError("secret provider text", request=request, response=response)


@pytest.mark.parametrize("status, words, calls", [
    (402, "out of credit", 1), (401, "refused the API key", 1), (503, "could not answer", 2),
])
def test_a_chosen_model_that_fails_is_never_replaced_by_rules(
    monkeypatch, tmp_path, status, words, calls
) -> None:
    model = Refused(status)
    evaluator = evaluation_service.Evaluator(model, "deepseek", "fake", PanelSettings(48, 16, 4))
    monkeypatch.setattr(evaluation_service, "choose_evaluator", lambda *_: evaluator)
    monkeypatch.setattr(evaluation_service, "EVALUATION_STORE", tmp_path)

    async def ready(*_args, **_kwargs):
        return LLMProviderDescriptor(
            "deepseek", "DeepSeek", "cloud", True, True, "ok",
            (LLMModelDescriptor(get_settings().deepseek_model, "fake"),),
        )

    monkeypatch.setattr(routes, "discover_llm_provider", ready)
    answer = client.post("/api/v1/simulations/run", json=payload(model_source="deepseek"))
    assert answer.status_code == 503 and words in answer.json()["detail"]
    assert "secret" not in answer.text and model.calls == calls

    # Nobody picked a model here, so the run goes on and says what happened.
    body = client.post("/api/v1/simulations/run", json=payload()).json()
    assert body["evaluation"]["source"] == "rules"
    assert words in body["evaluation"]["note"] and "fixed rules" in body["evaluation"]["note"]


@pytest.mark.asyncio
async def test_the_catalog_shows_deepseek_credit(monkeypatch) -> None:
    monkeypatch.setattr(llm_catalog, "_credit", None)
    settings = Settings(_env_file=None, DEEPSEEK_LIVE_ENABLED=True)

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/user/balance":
            assert request.headers["Authorization"] == "Bearer test-key"
            return httpx.Response(200, json={"is_available": True, "balance_infos": [
                {"currency": "USD", "total_balance": "0.11"}, {"currency": "CNY", "total_balance": "7.10"}
            ]})
        return httpx.Response(200, json={"models": []})

    catalog = await llm_catalog.discover_llm_providers(
        settings, deepseek_api_key="test-key", transport=httpx.MockTransport(answer)
    )
    assert catalog.providers[0].credit_usd == pytest.approx(1.11)

    monkeypatch.setattr(llm_catalog, "_credit", None)
    broken = await llm_catalog.discover_llm_providers(
        settings, deepseek_api_key="test-key",
        transport=httpx.MockTransport(lambda _: httpx.Response(500)),
    )
    assert broken.providers[0].available and broken.providers[0].credit_usd is None
