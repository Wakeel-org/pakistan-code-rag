from __future__ import annotations

from typing import Any

import httpx

from app.config import settings


def _body(question: str, filters: dict[str, Any] | None) -> dict[str, Any]:
    body: dict[str, Any] = {"question": question}
    if filters:
        body["filters"] = {k: v for k, v in filters.items() if v is not None and v != ""}
    return body


def query_rag(question: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    with httpx.Client(timeout=settings.query_timeout_sec) as client:
        resp = client.post(
            f"{settings.rag_agent_url.rstrip('/')}/query",
            json=_body(question, filters),
        )
        resp.raise_for_status()
        return resp.json()


def search_rag(question: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    with httpx.Client(timeout=settings.query_timeout_sec) as client:
        resp = client.post(
            f"{settings.rag_agent_url.rstrip('/')}/search",
            json=_body(question, filters),
        )
        resp.raise_for_status()
        data = resp.json()
    citations = data.get("citations") or []
    return {
        "answer": "",
        "citations": citations,
        "plan": data.get("plan") or [],
        "evidence_count": data.get("evidence_count", len(citations)),
        "iterations": 1,
        "mode": "search",
    }
