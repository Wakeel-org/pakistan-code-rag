from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.citations.pk_formatter import enrich_citation
from app.config import settings


def _load(name: str) -> Any:
    path = settings.mock_dir / name
    return json.loads(path.read_text(encoding="utf-8"))


def mock_query_response() -> dict[str, Any]:
    data = _load("query_response.json")
    data["citations"] = [enrich_citation(c) for c in data.get("citations", [])]
    return data


def mock_documents() -> tuple[list[dict[str, Any]], int]:
    data = _load("documents.json")
    return data["documents"], data.get("total", len(data["documents"]))


def mock_subgraph() -> dict[str, Any]:
    return _load("subgraph.json")


def mock_matter() -> dict[str, Any]:
    return _load("matter.json")


def mock_search_response() -> dict[str, Any]:
    data = mock_query_response()
    return {
        "answer": "",
        "citations": data.get("citations", []),
        "plan": ["search_only: mock chunks"],
        "evidence_count": len(data.get("citations", [])),
        "iterations": 1,
        "mode": "search",
    }
