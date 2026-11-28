from pydantic import BaseModel, Field, field_validator

from app.api.retrieval_engine.schemas.validators import normalize_optional_lowercase

from .response import Citation

class QueryRequest(BaseModel):
    text: str = Field(min_length=5, max_length=1000)
    domain: str | None = Field(None, max_length=50)
    topic: str | None = Field(None, max_length=50)

    @field_validator("domain", "topic")
    @classmethod
    def normalize_lowercase(cls, v: str | None) -> str | None:
        """Normalize optional filters to lowercase."""
        return normalize_optional_lowercase(v)

class Metadata(BaseModel):
    tokens: int = Field(ge=0)
    cost: float = Field(ge=0.0)
    model: str | None = None
    provider: str | None = None

class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    metadata: Metadata

class LLMAnswer(BaseModel):
    answer: str
