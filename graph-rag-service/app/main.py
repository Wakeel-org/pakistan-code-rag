from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import settings
from app.qdrant_store import EDGE_FIELDS, get_client, get_entity_summary, scroll_neighbors_via_edge
from app.traversal import bfs_traverse

app = FastAPI(title="Graph RAG Service", version="1.0.0")


class TraverseRequest(BaseModel):
    seed_entity_ids: list[str] = Field(..., min_length=1)
    edges: list[str] | None = None
    max_depth: int = Field(default=2, ge=1, le=5)
    max_nodes: int = Field(default=50, ge=1, le=200)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "collection": settings.qdrant_collection}


@app.get("/graph/neighbors/{entity_id}")
def graph_neighbors(
    entity_id: str,
    edge: str = Query(default="cites"),
    depth: int = Query(default=1, ge=1, le=3),
) -> dict:
    if edge not in EDGE_FIELDS:
        raise HTTPException(400, f"edge must be one of {EDGE_FIELDS}")

    client = get_client()
    summary = get_entity_summary(client, entity_id)
    if not summary:
        raise HTTPException(404, f"entity not found: {entity_id}")

    neighbor_ids = scroll_neighbors_via_edge(client, entity_id, edge)
    if edge in ("cites", "amends"):
        from app.qdrant_store import expand_outgoing

        neighbor_ids = sorted(set(neighbor_ids) | set(expand_outgoing(client, entity_id, edge)))

    neighbors = []
    for nid in neighbor_ids[:50]:
        s = get_entity_summary(client, nid)
        if s:
            neighbors.append(s)

    if depth > 1 and neighbors:
        sub = bfs_traverse(
            client,
            [n["entity_id"] for n in neighbors[:10]],
            edges=[edge],
            max_depth=depth - 1,
            max_nodes=30,
        )
        return {
            "entity_id": entity_id,
            "edge": edge,
            "depth": depth,
            "center": summary,
            "neighbors": neighbors,
            "subgraph": sub,
        }

    return {
        "entity_id": entity_id,
        "edge": edge,
        "depth": depth,
        "center": summary,
        "neighbors": neighbors,
    }


@app.post("/traverse")
def traverse(req: TraverseRequest) -> dict:
    client = get_client()
    return bfs_traverse(
        client,
        req.seed_entity_ids,
        edges=req.edges,
        max_depth=req.max_depth,
        max_nodes=req.max_nodes,
    )
