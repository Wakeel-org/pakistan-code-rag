from __future__ import annotations

from typing import Any

import httpx

from app.config import settings


def traverse(
    seed_entity_ids: list[str],
    edges: list[str] | None = None,
    max_depth: int = 2,
    max_nodes: int = 30,
) -> dict[str, Any]:
    with httpx.Client(base_url=settings.graph_rag_url.rstrip("/"), timeout=180.0) as http:
        resp = http.post(
            "/traverse",
            json={
                "seed_entity_ids": seed_entity_ids,
                "edges": edges,
                "max_depth": max_depth,
                "max_nodes": max_nodes,
            },
        )
        resp.raise_for_status()
        return resp.json()
