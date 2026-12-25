"""Keep the test suite offline: no test may reach a real model provider.

Set before any project import so the cached settings pick the values up. Tests that
exercise a provider pass a fake one explicitly.
"""

import os

import pytest

os.environ["DEEPSEEK_LIVE_ENABLED"] = "false"
os.environ["ADDED_PROVIDERS_ENABLED"] = "false"
os.environ["MODEL_COUNCIL_EVALUATION_MODE"] = "rules"
# Repeated runs use worker processes; tests that need them turn them on.
os.environ["MODEL_COUNCIL_UNCERTAINTY_RUNS"] = "0"


@pytest.fixture(autouse=True, scope="session")
def logs_outside_the_project(tmp_path_factory):
    """Test runs must not fill the folder where people look up their own runs."""
    from backend.app.services import run_audit_service

    run_audit_service.AUDIT_ROOT = tmp_path_factory.mktemp("model-runs")
