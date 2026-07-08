from __future__ import annotations

from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.config import settings

EDGE_FIELDS = ("cites", "cited_by", "amended_by", "amends")


def get_client() -> QdrantClient:
    return QdrantClient(
        url=settings.qdrant_url,
        timeout=settings.qdrant_timeout_sec,
    )


def entity_filter(entity_id: str) -> qm.Filter:
    return qm.Filter(
        must=[qm.FieldCondition(key="entity_id", match=qm.MatchValue(value=entity_id))]
    )


def edge_contains_filter(entity_id: str, edge: str) -> qm.Filter:
    return qm.Filter(
        must=[
            qm.FieldCondition(
                key=edge,
                match=qm.MatchAny(any=[entity_id]),
            )
        ]
    )


def scroll_entity_chunks(
    client: QdrantClient,
    entity_id: str,
    limit: int = 50,
) -> list[dict[str, Any]]:
    points, _ = client.scroll(
        collection_name=settings.qdrant_collection,
        scroll_filter=entity_filter(entity_id),
        limit=limit,
        with_payload=True,
        with_vectors=False,
    )
    return [_payload(p) for p in points]


def scroll_neighbors_via_edge(
    client: QdrantClient,
    entity_id: str,
    edge: str,
    limit: int = 100,
) -> list[str]:
    """Return entity_ids linked through edge field containing entity_id."""
    points, _ = client.scroll(
        collection_name=settings.qdrant_collection,
        scroll_filter=edge_contains_filter(entity_id, edge),
        limit=limit,
        with_payload=True,
        with_vectors=False,
    )
    neighbor_ids: set[str] = set()
    for p in points:
        payload = _payload(p)
        src = payload.get("entity_id")
        if src and src != entity_id:
            neighbor_ids.add(src)
        for nid in payload.get(edge) or []:
            if nid != entity_id:
                neighbor_ids.add(nid)
    return sorted(neighbor_ids)


def get_entity_summary(client: QdrantClient, entity_id: str) -> dict[str, Any] | None:
    chunks = scroll_entity_chunks(client, entity_id, limit=5)
    if not chunks:
        return None
    first = chunks[0]
    return {
        "entity_id": entity_id,
        "title": first.get("title"),
        "doc_type": first.get("doc_type"),
        "year": first.get("year"),
        "source_file": first.get("source_file"),
        "jurisdiction": first.get("jurisdiction"),
        "cites": first.get("cites") or [],
        "cited_by": first.get("cited_by") or [],
        "amended_by": first.get("amended_by") or [],
        "amends": first.get("amends") or [],
        "chunk_ids": [c.get("chunk_id") for c in chunks if c.get("chunk_id")],
    }


def expand_outgoing(
    client: QdrantClient,
    entity_id: str,
    edge: str,
) -> list[str]:
    chunks = scroll_entity_chunks(client, entity_id, limit=20)
    neighbors: set[str] = set()
    for c in chunks:
        for nid in c.get(edge) or []:
            if nid != entity_id:
                neighbors.add(nid)
    return sorted(neighbors)


def _payload(point: Any) -> dict[str, Any]:
    return dict(point.payload or {})
