from fastapi import APIRouter, HTTPException, status

from backend.app.schemas.simulation import (
    DialogueMode,
    FullLiveSimulationRequest,
    FullLiveStartResponse,
    FullLiveStatusView,
    ModelSource,
    PopulationPreviewView,
    RunProgressView,
    SimulationPreviewRequest,
    SimulationPreviewResponse,
    SimulationRunResponse,
)
from backend.app.core.config import get_settings
from backend.app.services import run_progress
from backend.app.services.evaluation_service import ModelFailed, chosen_model
from backend.app.services.full_live_jobs import (
    FullLiveJobRecord,
    FullLiveJobStatus,
    full_live_job_manager,
)
from backend.app.services.full_live_service import (
    FullLiveConfigurationError,
    start_full_live_job,
)
from backend.app.services.llm_catalog import discover_llm_provider
from backend.app.services.run_progress import RunCancelled
from backend.app.services.simulation_service import (
    build_simulation_preview,
    preview_population,
    run_simulation,
)
from simulation.population.audience import AudienceTooNarrow

router = APIRouter(prefix="/simulations", tags=["simulations"])


def _progress_ratio(job: FullLiveJobRecord) -> float:
    if job.status is FullLiveJobStatus.completed:
        return 1.0
    if job.total_conversations is not None:
        if job.total_conversations == 0:
            return 0.0
        return min(1.0, job.processed_conversations / job.total_conversations)
    if job.status in {FullLiveJobStatus.simulating, FullLiveJobStatus.cancelling}:
        return 0.05
    return 0.0


def _full_live_status_view(job: FullLiveJobRecord) -> FullLiveStatusView:
    progress = run_progress.find(job.job_id)
    return FullLiveStatusView(
        job_id=job.job_id,
        status=job.status.value,
        product_name=job.product_name,
        population_mode=job.population_mode,
        population_size=job.population_size,
        rounds=job.rounds,
        seed=job.seed,
        estimated_upper_bound_conversations=job.estimated_upper_bound_conversations,
        llm_provider=job.llm_provider,
        llm_model=job.llm_model,
        total_conversations=job.total_conversations,
        processed_conversations=job.processed_conversations,
        successful_renders=job.successful_renders,
        fallback_count=job.fallback_count,
        progress_ratio=_progress_ratio(job),
        prompt_tokens=job.prompt_tokens,
        prompt_cache_hit_tokens=job.prompt_cache_hit_tokens,
        prompt_cache_miss_tokens=job.prompt_cache_miss_tokens,
        completion_tokens=job.completion_tokens,
        total_tokens=job.total_tokens,
        cache_hit_ratio=job.cache_hit_ratio,
        average_latency_ms=job.average_latency_ms,
        max_latency_ms=job.max_latency_ms,
        estimated_cost_usd=job.estimated_cost_usd,
        provider_model=job.provider_model,
        error_message=job.error_message,
        cancel_requested=job.cancel_requested,
        stage=progress.stage if progress is not None else None,
        stage_done=progress.done if progress is not None else 0,
        stage_total=progress.total if progress is not None else 0,
    )


@router.post("/preview", response_model=SimulationPreviewResponse)
def preview_simulation(request: SimulationPreviewRequest) -> SimulationPreviewResponse:
    return build_simulation_preview(request)


@router.post("/population", response_model=PopulationPreviewView)
def preview_people(request: SimulationPreviewRequest) -> PopulationPreviewView:
    try:
        return preview_population(request)
    except AudienceTooNarrow as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/progress/{run_id}", response_model=RunProgressView)
def get_run_progress(run_id: str) -> RunProgressView:
    progress = run_progress.find(run_id)
    if progress is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="This run is not active.")
    return RunProgressView(
        stage=progress.stage,
        done=progress.done,
        total=progress.total,
        elapsed_ms=progress.elapsed_ms,
    )


@router.post("/progress/{run_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
def cancel_run(run_id: str) -> None:
    progress = run_progress.find(run_id)
    if progress is not None:
        progress.cancelled = True


async def _require_chosen_model(request: SimulationPreviewRequest) -> None:
    """Refuse a run whose chosen model is missing instead of quietly using fixed rules."""
    if request.model_source not in {ModelSource.deepseek, ModelSource.ollama}:
        return
    settings = get_settings()
    chosen = chosen_model(request, settings)
    assert chosen is not None
    provider_id, model_id = chosen
    found = await discover_llm_provider(provider_id, settings)
    if found is None or not found.available:
        reason = found.status_message if found is not None else "unknown provider"
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{reason}. Pick another model source, or fix this one and try again.",
        )
    if model_id not in {model.id for model in found.models}:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"The model {model_id} is not installed. Refresh the list and pick another.",
        )


@router.post(
    "/full-live",
    response_model=FullLiveStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_full_live_simulation(
    request: FullLiveSimulationRequest,
) -> FullLiveStartResponse:
    try:
        job = await start_full_live_job(request)
    except FullLiveConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return FullLiveStartResponse(
        job_id=job.job_id,
        status=FullLiveJobStatus.queued.value,
        estimated_upper_bound_conversations=job.estimated_upper_bound_conversations,
        llm_provider=job.llm_provider,
        llm_model=job.llm_model,
    )


@router.get("/full-live/{job_id}", response_model=FullLiveStatusView)
async def get_full_live_simulation_status(job_id: str) -> FullLiveStatusView:
    job = await full_live_job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Full Live job not found.")
    return _full_live_status_view(job)


@router.get("/full-live/{job_id}/result", response_model=SimulationRunResponse)
async def get_full_live_simulation_result(job_id: str) -> SimulationRunResponse:
    job = await full_live_job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Full Live job not found.")
    if job.status is FullLiveJobStatus.cancelled:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Full Live job was cancelled.")
    if job.status is FullLiveJobStatus.failed:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=job.error_message or "Full Live job failed.",
        )
    if job.status is not FullLiveJobStatus.completed or job.result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Full Live result is not ready yet.",
        )
    return job.result


@router.post("/full-live/{job_id}/cancel", response_model=FullLiveStatusView)
async def cancel_full_live_simulation(job_id: str) -> FullLiveStatusView:
    job = await full_live_job_manager.request_cancel(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Full Live job not found.")
    return _full_live_status_view(job)


@router.post("/run", response_model=SimulationRunResponse)
async def execute_simulation(request: SimulationPreviewRequest) -> SimulationRunResponse:
    if request.dialogue_mode is DialogueMode.full_live:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Full Live must use the asynchronous /simulations/full-live job endpoint.",
        )
    await _require_chosen_model(request)
    try:
        return await run_simulation(request)
    except AudienceTooNarrow as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except RunCancelled as exc:
        raise HTTPException(499, detail="The run was stopped.") from exc
    except ModelFailed as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
