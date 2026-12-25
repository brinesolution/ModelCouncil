import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.main import app
from backend.app.schemas.simulation import FullLiveSimulationRequest, SimulationPreviewRequest
from backend.app.services import evaluation_service
from simulation.evaluation.evaluator import PanelSettings
from tests.simulation.evaluation_fakes import FakeModel

client = TestClient(app)


def payload(**changes) -> dict:
    body = {
        "product": {"name": "BoilPro", "category": "Kitchen", "pitch": "A steel kettle that boils fast.", "price": 899},
        "population_mode": "small",
        "rounds": 4,
        "seed": 5,
        "launch_window_days": 40,
    }
    body.update(changes)
    return body


def configured(**changes):
    return get_settings().model_copy(update=changes)


@pytest.fixture
def fake_model(monkeypatch, tmp_path):
    model = FakeModel()
    evaluator = evaluation_service.Evaluator(model, "deepseek", "fake", PanelSettings(100, 16, 8))
    monkeypatch.setattr(evaluation_service, "choose_evaluator", lambda *_: evaluator)
    monkeypatch.setattr(evaluation_service, "EVALUATION_STORE", tmp_path)
    return model


def test_run_returns_the_model_based_launch_view(fake_model) -> None:
    response = client.post("/api/v1/simulations/run", json=payload())
    assert response.status_code == 200
    body = response.json()
    evaluation = body["evaluation"]
    assert evaluation["source"] == "llm" and evaluation["note"] is None
    assert (evaluation["direct_consumers"], evaluation["matched_consumers"]) == (100, 150)
    assert evaluation["estimated_cost_usd"] > 0
    assert len(evaluation["claims"]) == 4
    assert body["market"]["window_days"] == 40
    assert body["replay"][-1]["simulated_minutes"] == 40 * 1440
    assert body["summary"]["final_aware_share"] == body["timeline"][-1]["aware_share"] < 1
    assert {segment["dimension"] for segment in body["segments"]} == {"Age", "Work", "Family", "Budget", "Place"}
    assert body["reasons"][0]["quotes"]
    assert body["selected_conversations"][0]["agent_a_profile"]["household_spend_per_person_inr"] > 0
    assert fake_model.closed

    calls = fake_model.calls
    again = client.post("/api/v1/simulations/run", json=payload()).json()
    assert fake_model.calls == calls and again["evaluation"]["from_saved_replies"]
    assert again["timeline"] == body["timeline"]


def test_consumers_who_need_it_score_higher(fake_model) -> None:
    body = client.post("/api/v1/simulations/run", json=payload()).json()
    family = {s["label"]: s["mean_intent"] for s in body["segments"] if s["dimension"] == "Family"}
    assert family["Child (3-11)"] > 3 * family["No children"]


def test_run_without_a_model_says_so() -> None:
    body = client.post("/api/v1/simulations/run", json=payload()).json()
    assert body["evaluation"]["source"] == "rules"
    assert "fixed rules" in body["evaluation"]["note"]
    assert body["reasons"] == [] and body["segments"]


def test_ranges_come_back_from_worker_processes(monkeypatch, fake_model) -> None:
    settings = configured(uncertainty_runs=1)
    monkeypatch.setattr("backend.app.services.simulation_service.get_settings", lambda: settings)
    try:
        body = client.post("/api/v1/simulations/run", json=payload()).json()
    finally:
        evaluation_service.shutdown_workers()
    assert body["ranges"]["runs"] == 2
    assert body["ranges"]["intent"]["low"] < body["ranges"]["intent"]["high"]


@pytest.mark.parametrize("change", [
    {"launch_window_days": 3}, {"advertising_reach": 1.0},
    {"product": {"name": "X", "pitch": "A long enough pitch.", "price": 5, "currency": "XYZ"}},
])
def test_unusable_inputs_are_refused(change) -> None:
    assert client.post("/api/v1/simulations/run", json=payload(**change)).status_code == 422


def test_evaluator_choice_follows_mode_key_and_full_live_provider() -> None:
    choose = evaluation_service.choose_evaluator
    request = SimulationPreviewRequest(**payload())
    live = {"deepseek_live_enabled": True, "deepseek_api_key": "test-key"}
    assert choose(request, configured(evaluation_mode="rules", **live)) is None
    assert choose(request, configured(evaluation_mode="auto", deepseek_live_enabled=False)) is None
    assert choose(request, configured(evaluation_mode="auto", **live)).provider_id == "deepseek"
    local = choose(request, configured(evaluation_mode="ollama"))
    assert (local.provider_id, local.model_id) == ("ollama", get_settings().ollama_evaluation_model)

    full = FullLiveSimulationRequest(
        **payload(dialogue_mode="full_live"), full_live_confirmed=True, llm_provider="ollama", llm_model="qwen3:4b"
    )
    picked = choose(full, configured(evaluation_mode="auto", **live))
    assert (picked.provider_id, picked.model_id) == ("ollama", "qwen3:4b")
