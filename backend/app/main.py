from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.router import api_router
from backend.app.core.config import get_settings
from backend.app.services.evaluation_service import shutdown_workers, warm_workers

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.uncertainty_runs > 0:
        warm_workers()
    yield
    shutdown_workers()


app = FastAPI(
    title="ModelCouncil API",
    version="0.1.0",
    description="Web API for synthetic consumer simulation and opinion dynamics.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "name": "ModelCouncil API",
        "status": "initialized",
        "docs": "/docs",
    }
