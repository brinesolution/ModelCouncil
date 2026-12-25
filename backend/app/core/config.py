from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = Field(default="development", alias="MODEL_COUNCIL_ENV")
    log_level: str = Field(default="INFO", alias="MODEL_COUNCIL_LOG_LEVEL")
    # "summary" logs runs and rounds. "full" adds every person and message, which
    # is much slower and writes tens of megabytes per run.
    audit_level: Literal["summary", "full"] = Field(
        default="summary", alias="MODEL_COUNCIL_AUDIT_LEVEL"
    )

    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(
        default="https://api.deepseek.com", alias="DEEPSEEK_BASE_URL"
    )
    deepseek_model: str = Field(default="deepseek-v4-flash", alias="DEEPSEEK_MODEL")
    deepseek_thinking: str = Field(default="disabled", alias="DEEPSEEK_THINKING")
    deepseek_live_enabled: bool = Field(default=False, alias="DEEPSEEK_LIVE_ENABLED")
    deepseek_render_concurrency: int = Field(
        default=10, ge=1, le=64, alias="DEEPSEEK_RENDER_CONCURRENCY"
    )
    deepseek_full_live_concurrency: int = Field(
        default=16, ge=1, le=64, alias="DEEPSEEK_FULL_LIVE_CONCURRENCY"
    )
    deepseek_max_live_requests_per_run: int = Field(
        default=10, ge=0, le=100, alias="DEEPSEEK_MAX_LIVE_REQUESTS_PER_RUN"
    )
    deepseek_cache_prime_requests: int = Field(
        default=1, ge=0, le=10, alias="DEEPSEEK_CACHE_PRIME_REQUESTS"
    )
    deepseek_cache_hit_usd_per_million: float = Field(
        default=0.0028, ge=0, alias="DEEPSEEK_CACHE_HIT_USD_PER_MILLION"
    )
    deepseek_cache_miss_usd_per_million: float = Field(
        default=0.14, ge=0, alias="DEEPSEEK_CACHE_MISS_USD_PER_MILLION"
    )
    deepseek_output_usd_per_million: float = Field(
        default=0.28, ge=0, alias="DEEPSEEK_OUTPUT_USD_PER_MILLION"
    )

    # Who reads the product and answers for the consumers. "auto" uses DeepSeek when
    # live calls are on, "ollama" uses the local model, "rules" uses no model.
    evaluation_mode: Literal["auto", "deepseek", "ollama", "gemini", "custom", "rules"] = Field(
        default="auto", alias="MODEL_COUNCIL_EVALUATION_MODE"
    )
    panel_size: int = Field(default=400, ge=16, le=5000, alias="MODEL_COUNCIL_PANEL_SIZE")
    panel_concurrency: int = Field(
        default=25, ge=1, le=100, alias="MODEL_COUNCIL_PANEL_CONCURRENCY"
    )
    uncertainty_runs: int = Field(
        default=4, ge=0, le=20, alias="MODEL_COUNCIL_UNCERTAINTY_RUNS"
    )
    # Processes for the extra launches. 0 picks a number that fits the free memory.
    workers: int = Field(default=0, ge=0, le=32, alias="MODEL_COUNCIL_WORKERS")
    # JSON object, for example {"USD": 92.5}. Overrides the built-in rates.
    fx_to_inr: dict[str, float] = Field(
        default_factory=dict, alias="MODEL_COUNCIL_FX_TO_INR"
    )

    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434", alias="OLLAMA_BASE_URL"
    )
    ollama_discovery_timeout_seconds: float = Field(
        default=2.0, gt=0, le=30, alias="OLLAMA_DISCOVERY_TIMEOUT_SECONDS"
    )
    ollama_request_timeout_seconds: float = Field(
        default=120.0, gt=0, le=900, alias="OLLAMA_REQUEST_TIMEOUT_SECONDS"
    )
    ollama_num_ctx: int = Field(
        default=4096, ge=512, le=32768, alias="OLLAMA_NUM_CTX"
    )

    # Services that people add their own key for. Without a key they stay switched off.
    added_providers_enabled: bool = Field(default=True, alias="ADDED_PROVIDERS_ENABLED")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    # What Google allows on a free key.
    gemini_requests_per_minute: int = Field(
        default=15, ge=1, le=10000, alias="GEMINI_REQUESTS_PER_MINUTE"
    )
    custom_api_key: str = Field(default="", alias="CUSTOM_API_KEY")
    custom_api_url: str = Field(default="", alias="CUSTOM_API_URL")
    custom_api_model: str = Field(default="", alias="CUSTOM_API_MODEL")
    custom_api_requests_per_minute: int = Field(
        default=15, ge=1, le=10000, alias="CUSTOM_API_REQUESTS_PER_MINUTE"
    )

    @property
    def ollama_context(self) -> int:
        """One window for every call. Two sizes would make Ollama load the model again."""
        return max(4096, self.ollama_num_ctx)

    ollama_evaluation_model: str = Field(
        default="qwen3:8b", alias="OLLAMA_EVALUATION_MODEL"
    )
    # A local model answers for a few people at a time, so its panel is smaller.
    ollama_panel_size: int = Field(default=48, ge=8, le=400, alias="OLLAMA_PANEL_SIZE")
    # Conversations a normal run has the local model write, at a few seconds each.
    ollama_max_live_requests_per_run: int = Field(
        default=4, ge=0, le=100, alias="OLLAMA_MAX_LIVE_REQUESTS_PER_RUN"
    )
    ollama_full_live_concurrency: int = Field(
        default=1, ge=1, le=8, alias="OLLAMA_FULL_LIVE_CONCURRENCY"
    )

    api_host: str = Field(default="127.0.0.1", alias="API_HOST")
    api_port: int = Field(default=8011, alias="API_PORT")
    web_origin: str = Field(default="http://localhost:3000", alias="WEB_ORIGIN")


def resolve_deepseek_api_key(
    settings: Settings,
    *,
    env_file: Path = PROJECT_ROOT / ".env",
) -> str:
    """Prefer the project-root .env key over a stale inherited process key.

    Runtime controls continue to use normal Pydantic settings precedence; this helper
    is intentionally limited to the DeepSeek secret because the project root .env is
    the documented local source of truth for that credential.
    """
    if env_file.exists():
        project_values = dotenv_values(env_file)
        project_key = project_values.get("DEEPSEEK_API_KEY")
        if isinstance(project_key, str) and project_key.strip():
            return project_key.strip()
    return settings.deepseek_api_key.strip()


def resolve_gemini_api_key(settings: Settings, *, env_file: Path = PROJECT_ROOT / ".env") -> str:
    """Read from the file each time, so a new key works without a restart."""
    if not settings.added_providers_enabled:
        return ""
    return _from_file("GEMINI_API_KEY", env_file) or settings.gemini_api_key.strip()


@dataclass(frozen=True, slots=True)
class CustomService:
    """Any online service that accepts requests in the OpenAI format."""

    api_key: str
    url: str
    model: str

    @property
    def missing(self) -> list[str]:
        values = {
            "CUSTOM_API_KEY": self.api_key,
            "CUSTOM_API_URL": self.url,
            "CUSTOM_API_MODEL": self.model,
        }
        return [name for name, value in values.items() if not value]


def resolve_custom_service(
    settings: Settings, *, env_file: Path = PROJECT_ROOT / ".env"
) -> CustomService:
    if not settings.added_providers_enabled:
        return CustomService("", "", "")
    return CustomService(
        api_key=_from_file("CUSTOM_API_KEY", env_file) or settings.custom_api_key.strip(),
        url=_from_file("CUSTOM_API_URL", env_file) or settings.custom_api_url.strip(),
        model=_from_file("CUSTOM_API_MODEL", env_file) or settings.custom_api_model.strip(),
    )


def _from_file(name: str, env_file: Path) -> str:
    if not env_file.exists():
        return ""
    return (dotenv_values(env_file).get(name) or "").strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
