from __future__ import annotations

from typing import Any

import httpx

from app.config import settings


def traverse(
    seed_entity_ids: list[str],
    edges: list[str] | None = None,
    max_depth: int = 2,
    max_nodes: int = 50,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "seed_entity_ids": seed_entity_ids,
        "max_depth": max_depth,
        "max_nodes": max_nodes,
    }
    if edges:
        body["edges"] = edges
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(f"{settings.graph_rag_url.rstrip('/')}/traverse", json=body)
        resp.raise_for_status()
        return resp.json()


def neighbors(entity_id: str, edge: str = "cites", depth: int = 1) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            f"{settings.graph_rag_url.rstrip('/')}/graph/neighbors/{entity_id}",
            params={"edge": edge, "depth": depth},
        )
        resp.raise_for_status()
        return resp.json()
