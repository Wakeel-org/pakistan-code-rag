from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class QueryFilters(BaseModel):
    jurisdiction: str | None = "PK"
    doc_type: str | None = None
    year_gte: int | None = None
    year_lte: int | None = None


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3)
    filters: QueryFilters | None = None


class Citation(BaseModel):
    entity_id: str
    source_file: str | None = None
    title: str | None = None
    chunk_id: str | None = None
    excerpt: str | None = None


class SearchResponse(BaseModel):
    citations: list[Citation]
    plan: list[str]
    evidence_count: int
    subgraph: dict[str, Any] | None = None


class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    plan: list[str]
    evidence_count: int
    iterations: int
    subgraph: dict[str, Any] | None = None
    insufficient: bool = False
    insufficient_reason: str | None = None
