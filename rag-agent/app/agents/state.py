from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from app.schemas.query import QueryFilters


class AgentState(TypedDict, total=False):
    question: str
    filters: QueryFilters | None
    sub_queries: list[str]
    plan_steps: Annotated[list[str], operator.add]
    evidence: list[dict[str, Any]]
    entity_ids: list[str]
    subgraph: dict[str, Any] | None
    reranked: list[dict[str, Any]]
    sufficient: bool
    iteration: int
    answer: str
    citations: list[dict[str, Any]]
