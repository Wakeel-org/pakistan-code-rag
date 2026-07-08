from __future__ import annotations

from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.config import settings


def get_client() -> QdrantClient:
    return QdrantClient(
        url=settings.qdrant_url,
        timeout=settings.qdrant_timeout_sec,
    )


def entity_filter(entity_id: str) -> qm.Filter:
    return qm.Filter(
        must=[qm.FieldCondition(key="entity_id", match=qm.MatchValue(value=entity_id))]
    )


def scroll_entity_chunks(entity_id: str, limit: int = 50) -> list[dict[str, Any]]:
    client = get_client()
    points, _ = client.scroll(
        collection_name=settings.qdrant_collection,
        scroll_filter=entity_filter(entity_id),
        limit=limit,
        with_payload=True,
        with_vectors=False,
    )
    return [dict(p.payload or {}) for p in points]


def get_chunk_by_id(chunk_id: str) -> dict[str, Any] | None:
    client = get_client()
    points, _ = client.scroll(
        collection_name=settings.qdrant_collection,
        scroll_filter=qm.Filter(
            must=[qm.FieldCondition(key="chunk_id", match=qm.MatchValue(value=chunk_id))]
        ),
        limit=1,
        with_payload=True,
        with_vectors=False,
    )
    if not points:
        return None
    return dict(points[0].payload or {})


def browse_documents(
    *,
    q: str | None = None,
    doc_type: str | None = None,
    year_gte: int | None = None,
    year_lte: int | None = None,
    limit: int = 5000,
) -> tuple[list[dict[str, Any]], int]:
    """Scroll chunks and dedupe by entity_id."""
    client = get_client()
    must: list[Any] = []
    if doc_type:
        must.append(qm.FieldCondition(key="doc_type", match=qm.MatchValue(value=doc_type)))
    if year_gte is not None:
        must.append(qm.FieldCondition(key="year", range=qm.Range(gte=year_gte)))
    if year_lte is not None:
        must.append(qm.FieldCondition(key="year", range=qm.Range(lte=year_lte)))

    scroll_filter = qm.Filter(must=must) if must else None
    seen: dict[str, dict[str, Any]] = {}
    offset = None
    total_estimate = 0

    while len(seen) < limit:
        points, offset = client.scroll(
            collection_name=settings.qdrant_collection,
            scroll_filter=scroll_filter,
            limit=100,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not points:
            break
        total_estimate += len(points)
        for p in points:
            payload = dict(p.payload or {})
            eid = payload.get("entity_id")
            if not eid or eid in seen:
                continue
            title = (payload.get("title") or "").lower()
            if q and q.lower() not in title and q.lower() not in (payload.get("source_file") or "").lower():
                continue
            seen[eid] = {
                "entity_id": eid,
                "title": payload.get("title"),
                "doc_type": payload.get("doc_type"),
                "year": payload.get("year"),
                "source_file": payload.get("source_file"),
                "jurisdiction": payload.get("jurisdiction"),
                "chunk_count": 1,
            }
        if offset is None:
            break

    docs = sorted(seen.values(), key=lambda d: (d.get("title") or "").lower())
    try:
        info = client.get_collection(settings.qdrant_collection)
        total = info.points_count or len(docs)
    except Exception:
        total = len(docs)
    return docs[:limit], total
