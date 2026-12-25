from __future__ import annotations

import asyncio
import os
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

from backend.app.core.config import PROJECT_ROOT, Settings, get_settings, resolve_deepseek_api_key
from backend.app.core.memory import free_memory_bytes, use_one_maths_thread
from backend.app.schemas.simulation import (
    FullLiveSimulationRequest,
    ModelSource,
    SimulationPreviewRequest,
)
from backend.app.services.added_providers import (
    ADDED,
    added_model,
    added_panel,
    build_added_provider,
)
from backend.app.services.run_progress import RunCancelled, RunProgress
from simulation.analytics.uncertainty import (
    UncertaintyResult,
    answer_groups,
    outcome_of,
    run_replicate,
    summarise,
)
from simulation.analytics.what_if import (
    PEOPLE as WHAT_IF_PEOPLE,
    REPEATS as WHAT_IF_REPEATS,
    WhatIfResult,
    build_scenarios,
    compare,
    run_scenario,
)
from simulation.audit.logger import RunAuditSink
from simulation.domain.agent import ConsumerAgent
from simulation.engine import SimulationConfig, SimulationResult
from simulation.evaluation.evaluator import PanelSettings, evaluate_product
from simulation.evaluation.models import ProductEvaluation
from simulation.llm.base import LLMProvider, close_provider
from simulation.llm.deepseek import DeepSeekProvider
from simulation.llm.ollama import OllamaProvider
from simulation.market.dynamics import MarketConfig
from simulation.product.knowledge import ProductKnowledge

EVALUATION_STORE = PROJECT_ROOT / "data" / "generated" / "evaluations"

PRICE_TEST_PEOPLE = 96
LOCAL_PRICE_TEST_PEOPLE = 16

RULES_NOTE = (
    "No AI model evaluated this product, so the run used fixed rules. "
    "Those react mainly to keywords and price, not to what the pitch means."
)


class ModelFailed(RuntimeError):
    """The model that the person picked could not judge the product."""


@dataclass(frozen=True, slots=True)
class Evaluator:
    provider: LLMProvider
    provider_id: str
    model_id: str
    settings: PanelSettings


def evaluate_for_run(
    request: SimulationPreviewRequest,
    product: ProductKnowledge,
    population: list[ConsumerAgent],
    *,
    audit: RunAuditSink | None = None,
    progress: RunProgress | None = None,
) -> ProductEvaluation:
    """Blocking entry point. Runs in the worker thread that owns the simulation."""
    progress = progress or RunProgress()
    evaluator = choose_evaluator(request, get_settings())
    if evaluator is None:
        return ProductEvaluation(note=RULES_NOTE)

    async def run() -> ProductEvaluation:
        work = asyncio.create_task(evaluate())
        try:
            # Cancelling closes the connection, which also stops a local model.
            while not (await asyncio.wait({work}, timeout=0.3))[0]:
                progress.check()
            return work.result()
        except RunCancelled:
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)
            raise
        finally:
            await close_provider(evaluator.provider)

    async def evaluate() -> ProductEvaluation:
        return await evaluate_product(
            product=product,
            population=population,
            provider=evaluator.provider,
            provider_id=evaluator.provider_id,
            model_id=evaluator.model_id,
            seed=request.seed,
            settings=evaluator.settings,
            store=EVALUATION_STORE,
            audit=audit,
            report=progress.report,
        )

    evaluation = asyncio.run(run())
    progress.check()
    if evaluation.source == "rules":
        # Rules give very different numbers, so they never stand in for a chosen model.
        if request.model_source != ModelSource.auto or isinstance(request, FullLiveSimulationRequest):
            raise ModelFailed(evaluation.note)
        evaluation.note = f"{evaluation.note} {RULES_NOTE}"
    return evaluation


def chosen_model(
    request: SimulationPreviewRequest, settings: Settings
) -> tuple[str, str] | None:
    """Provider and model for this run, or None for fixed rules."""
    if isinstance(request, FullLiveSimulationRequest):
        # A Full Live run stays with the provider the person picked, unless the server
        # is set to judge products by fixed rules.
        if settings.evaluation_mode == ModelSource.rules:
            return None
        return request.llm_provider, request.llm_model
    source = request.model_source.value
    if source == ModelSource.auto:
        source = "deepseek" if settings.evaluation_mode == "auto" else settings.evaluation_mode
    if source == ModelSource.rules:
        return None
    if source == ModelSource.ollama:
        return "ollama", request.model_id or settings.ollama_evaluation_model
    if source in ADDED:
        return source, added_model(source, settings)
    return "deepseek", settings.deepseek_model


def choose_evaluator(request: SimulationPreviewRequest, settings: Settings) -> Evaluator | None:
    chosen = chosen_model(request, settings)
    if chosen is None:
        return None
    provider_id, model_id = chosen
    price_test = request.price_test and bool(request.product.price)

    if provider_id == "ollama":
        return Evaluator(
            provider=OllamaProvider(
                base_url=settings.ollama_base_url,
                model=model_id,
                timeout_seconds=settings.ollama_request_timeout_seconds,
                # A batch of people does not fit in a smaller window.
                context_window=settings.ollama_context,
            ),
            provider_id=provider_id,
            model_id=model_id,
            settings=PanelSettings(
                panel_size=request.respondents or settings.ollama_panel_size,
                batch_size=8,
                concurrency=settings.ollama_full_live_concurrency,
                local=True,
                price_test_people=LOCAL_PRICE_TEST_PEOPLE if price_test else 0,
            ),
        )

    if provider_id in ADDED:
        added = build_added_provider(provider_id, settings)
        if added is None:
            return None
        return Evaluator(
            provider=added,
            provider_id=provider_id,
            model_id=model_id,
            settings=added_panel(request.respondents, price_test),
        )

    api_key = resolve_deepseek_api_key(settings)
    if provider_id != "deepseek" or not settings.deepseek_live_enabled or not api_key:
        return None
    return Evaluator(
        provider=DeepSeekProvider(
            api_key=api_key,
            base_url=settings.deepseek_base_url,
            model=model_id,
            thinking=settings.deepseek_thinking,
        ),
        provider_id=provider_id,
        model_id=model_id,
        settings=PanelSettings(
            panel_size=request.respondents or settings.panel_size,
            batch_size=16,
            concurrency=settings.panel_concurrency,
            price_test_people=PRICE_TEST_PEOPLE if price_test else 0,
        ),
    )


# -- repeated runs ---------------------------------------------------------------------

_pool: ProcessPoolExecutor | None = None
_pool_lock = Lock()


_WORKER_BYTES = 250 * 1024**2
_KEEP_FREE_BYTES = 1024**3


def _workers() -> int:
    chosen = get_settings().workers
    if chosen:
        return chosen
    limit = min(8, (os.cpu_count() or 2) // 2)
    free = free_memory_bytes()
    if free is not None:
        limit = min(limit, (free - _KEEP_FREE_BYTES) // _WORKER_BYTES)
    return max(1, int(limit))


def _executor(workers: int | None = None) -> ProcessPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(
                max_workers=workers or _workers(), initializer=use_one_maths_thread
            )
        return _pool


def _ready() -> bool:
    """Unpickling this in a worker imports the simulation there."""
    return True


def warm_workers() -> None:
    """Start the worker processes early so the first run does not wait for them."""
    try:
        for _ in range(_workers()):
            _executor().submit(_ready)
    except (OSError, RuntimeError):
        shutdown_workers()


def shutdown_workers() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.shutdown(wait=False, cancel_futures=True)
            _pool = None


class RepeatRuns:
    """Start extra runs next to the main one: repeats for ranges, and what-if versions."""

    def __init__(
        self,
        *,
        product: ProductKnowledge,
        population: list[ConsumerAgent],
        config: SimulationConfig,
        evaluation: ProductEvaluation | None,
        market: MarketConfig | None,
        count: int,
        what_if: bool = False,
    ) -> None:
        self._seed = config.seed
        self._futures = []
        self._launch = (product, population, config, evaluation, market)
        self._count = count
        self._evaluation = evaluation
        self._scenario_runs: dict = {}
        self._scenario_keys: list[str] = []
        self._scenario_people = 0
        if count > 0:
            try:
                self._futures = self._start_repeats()
                if what_if and market is not None:
                    self._start_scenarios(product, population, config, evaluation, market)
            except (OSError, RuntimeError):
                shutdown_workers()

    def _start_repeats(self, workers: int | None = None) -> list[Future]:
        return [
            _executor(workers).submit(run_replicate, *self._launch, index)
            for index in range(self._count)
        ]

    def _start_scenarios(self, product, population, config, evaluation, market) -> None:
        people = population[:WHAT_IF_PEOPLE]
        ids = {agent.agent_id for agent in people}
        slim = (
            replace(
                evaluation,
                verdicts={
                    key: replace(verdict, quote="")
                    for key, verdict in evaluation.verdicts.items()
                    if key in ids or verdict.donor_id is None
                },
            )
            if evaluation is not None
            else None
        )
        scenarios = build_scenarios(config, market, evaluation)
        self._scenario_people = len(people)
        self._scenario_keys = [scenario.key for scenario in scenarios]
        self._scenario_runs = {
            (scenario.key, index): _executor().submit(
                run_scenario, product, people, scenario, slim, index
            )
            for index in range(WHAT_IF_REPEATS)
            for scenario in scenarios
        }

    def finish_all(
        self, result: SimulationResult
    ) -> tuple[UncertaintyResult | None, WhatIfResult | None]:
        return self.finish(result), self.finish_scenarios()

    def finish_scenarios(self) -> WhatIfResult | None:
        if not self._scenario_runs:
            return None
        try:
            outcomes = {
                key: future.result(timeout=600) for key, future in self._scenario_runs.items()
            }
        except Exception:
            shutdown_workers()
            return None
        return compare(self._scenario_keys, outcomes, self._scenario_people, WHAT_IF_REPEATS)

    def cancel(self) -> None:
        for future in (*self._futures, *self._scenario_runs.values()):
            future.cancel()

    def finish(self, result: SimulationResult) -> UncertaintyResult | None:
        """Ranges are extra information, so failed workers only drop them."""
        if not self._futures:
            return None
        try:
            try:
                outcomes = [future.result(timeout=600) for future in self._futures]
            except BrokenProcessPool:
                # Usually too little memory, so try once more with a single worker.
                shutdown_workers()
                self._futures = self._start_repeats(workers=1)
                outcomes = [future.result(timeout=600) for future in self._futures]
                # Later runs may use more again.
                shutdown_workers()
        except Exception:
            shutdown_workers()
            return None
        return summarise(
            [outcome_of(result), *outcomes],
            seed=self._seed,
            groups=answer_groups(result.population, self._evaluation),
        )


def calibration_path() -> Path:
    return PROJECT_ROOT / "data" / "calibration" / "india_population_2026.json"
