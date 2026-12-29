from pydantic import BaseModel, Field, field_validator

from backend.core.url_safety import validate_public_url


class IngestRequest(BaseModel):
    source: str = Field(description="Public http(s) URL to ingest (files go through /research/upload)")
    title: str = Field(description="Human-readable document title")
    domain: str | None = Field(default=None, description="Optional domain tag for filtering during retrieval")

    @field_validator("source")
    @classmethod
    def source_must_be_public_url(cls, value: str) -> str:
        return validate_public_url(value)


class IngestResponse(BaseModel):
    document_id: str
    title: str
    status: str


class QueryRequest(BaseModel):
    query: str = Field(description="Research question to answer")
    top_k: int = Field(default=8, description="Number of chunks to retrieve from the vector store")
    domain: str | None = Field(default=None, description="Filter retrieval to a specific domain")
    session_id: str | None = Field(default=None, description="Session ID for conversation memory")
    document_id: str | None = Field(
        default=None,
        description="Restrict retrieval to a single uploaded document (doc-scoped chat). "
                    "When set, retrieval only searches this document and web fallback is disabled.",
    )


class SourceItem(BaseModel):
    document_id: str
    chunk_index: int
    page_number: int | None
    score: float
    title: str | None = None
    text: str | None = None


class QueryResponse(BaseModel):
    answer: str
    chunks_used: int
    sources: list[SourceItem]


class AsyncIngestResponse(BaseModel):
    task_id: str
    status: str
    message: str


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    result: dict | None = None
    error: str | None = None
