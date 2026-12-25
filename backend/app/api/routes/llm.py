import httpx
from fastapi import APIRouter, HTTPException

from backend.app.core.config import get_settings
from backend.app.schemas.llm import (
    LLMModelView,
    LLMProviderCatalogView,
    LLMProviderView,
    WarmModelRequest,
)
from backend.app.services.llm_catalog import discover_llm_providers, warm_ollama_model
from simulation.llm.failures import describe_failure

router = APIRouter(prefix="/llm", tags=["llm"])


@router.get("/providers", response_model=LLMProviderCatalogView)
async def list_llm_providers() -> LLMProviderCatalogView:
    catalog = await discover_llm_providers(get_settings())
    return LLMProviderCatalogView(
        providers=[
            LLMProviderView(
                id=provider.id,
                label=provider.label,
                kind=provider.kind,
                available=provider.available,
                reachable=provider.reachable,
                status_message=provider.status_message,
                credit_usd=provider.credit_usd,
                models=[
                    LLMModelView(
                        id=model.id,
                        label=model.label,
                        size_bytes=model.size_bytes,
                        parameter_size=model.parameter_size,
                        quantization=model.quantization,
                        recommended=model.recommended,
                    )
                    for model in provider.models
                ],
            )
            for provider in catalog.providers
        ]
    )


@router.post("/warm", status_code=204)
async def warm_local_model(request: WarmModelRequest) -> None:
    """Loads a local model ahead of a run, so that the run does not wait for it."""
    try:
        await warm_ollama_model(request.model_id, get_settings())
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=describe_failure(exc, "ollama")) from exc
