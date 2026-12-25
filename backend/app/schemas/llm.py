from pydantic import BaseModel, Field


class LLMModelView(BaseModel):
    id: str
    label: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    recommended: bool = False


class LLMProviderView(BaseModel):
    id: str
    label: str
    kind: str
    available: bool
    reachable: bool
    status_message: str
    models: list[LLMModelView]
    credit_usd: float | None = None


class WarmModelRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=200)


class LLMProviderCatalogView(BaseModel):
    providers: list[LLMProviderView]
