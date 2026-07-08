from __future__ import annotations

from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.config import settings
from app.clients.ollama import embed
from app.schemas.query import QueryFilters


def get_client() -> QdrantClient:
    return QdrantClient(
        url=settings.qdrant_url,
        timeout=settings.qdrant_timeout_sec,
    )


def build_filter(filters: QueryFilters | None) -> qm.Filter | None:
    if not filters:
        return None
    must: list[qm.FieldCondition] = []
    if filters.jurisdiction:
        must.append(
            qm.FieldCondition(key="jurisdiction", match=qm.MatchValue(value=filters.jurisdiction))
        )
    if filters.doc_type:
        must.append(
            qm.FieldCondition(key="doc_type", match=qm.MatchValue(value=filters.doc_type))
        )
    if filters.year_gte is not None:
        must.append(qm.FieldCondition(key="year", range=qm.Range(gte=filters.year_gte)))
    if filters.year_lte is not None:
        must.append(qm.FieldCondition(key="year", range=qm.Range(lte=filters.year_lte)))
    return qm.Filter(must=must) if must else None


def search(
    query: str,
    filters: QueryFilters | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    client = get_client()
    vector = embed(query)
    qfilter = build_filter(filters)
    kwargs: dict[str, Any] = {
        "collection_name": settings.qdrant_collection,
        "query_filter": qfilter,
        "limit": limit,
        "with_payload": True,
    }
    if hasattr(client, "query_points"):
        resp = client.query_points(query=vector, **kwargs)
        hits = resp.points
    else:
        hits = client.search(query_vector=vector, **kwargs)

    chunks: list[dict[str, Any]] = []
    for hit in hits:
        payload = dict(hit.payload or {})
        payload["score"] = getattr(hit, "score", None)
        chunks.append(payload)
    return chunks


def get_chunks_by_entity_ids(entity_ids: list[str], limit_per_entity: int = 3) -> list[dict[str, Any]]:
    client = get_client()
    out: list[dict[str, Any]] = []
    for eid in entity_ids:
        points, _ = client.scroll(
            collection_name=settings.qdrant_collection,
            scroll_filter=qm.Filter(
                must=[qm.FieldCondition(key="entity_id", match=qm.MatchValue(value=eid))]
            ),
            limit=limit_per_entity,
            with_payload=True,
            with_vectors=False,
        )
        for p in points:
            payload = dict(p.payload or {})
            out.append(payload)
    return out
