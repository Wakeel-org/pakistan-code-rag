#!/usr/bin/env python3
"""
Post-ingest pass: link amending documents to amended acts in Qdrant payloads.

Scans chunk text for references to other acts (Act No. X of YYYY) and gazette
amendment language, then sets `amends` on the amending entity and `amended_by`
on the target entity.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

# Allow importing ingestion metadata helpers
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))

from metadata import ACT_REF_RE, canonical_act_id, entity_id_from_file  # noqa: E402

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION = os.getenv("QDRANT_COLLECTION", "pk_legal")
CORPUS_DIR = Path(os.getenv("CORPUS_DIR", str(ROOT / "PakLAW")))

AMENDMENT_PHRASES = re.compile(
    r"(?:amendment\s+of|amended\s+to\s+the\s+extent|is\s+hereby\s+amended|"
    r"shall\s+be\s+amended|substituted|inserted\s+in)",
    re.IGNORECASE,
)


def act_key(act_no: str, year: str) -> str:
    return canonical_act_id(act_no, year)


def build_title_index(client: QdrantClient) -> dict[str, str]:
    """Map entity_id -> title for all documents (first chunk per entity)."""
    index: dict[str, str] = {}
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION,
            limit=200,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not points:
            break
        for p in points:
            pl = p.payload or {}
            eid = pl.get("entity_id")
            if eid and eid not in index:
                index[eid] = (pl.get("title") or "").lower()
        if offset is None:
            break
    return index


def build_act_registry(client: QdrantClient) -> dict[str, str]:
    """Map act_{no}_{year} hash -> entity_id from indexed documents."""
    registry: dict[str, str] = {}
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION,
            limit=200,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not points:
            break
        for p in points:
            pl = p.payload or {}
            eid = pl.get("entity_id")
            title = pl.get("title") or ""
            year = pl.get("year")
            if not eid:
                continue
            for m in ACT_REF_RE.finditer(title + " " + (pl.get("text") or "")[:2000]):
                registry[act_key(m.group(1), m.group(2))] = eid
            if year and "penal code" in title.lower():
                registry[act_key("45", "1860")] = eid  # PPC common numbering
        if offset is None:
            break
    return registry


def scan_amendment_edges(client: QdrantClient, registry: dict[str, str]) -> dict[str, set[str]]:
    """amender_entity_id -> set of amended entity_ids."""
    edges: dict[str, set[str]] = defaultdict(set)
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION,
            limit=100,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not points:
            break
        for p in points:
            pl = p.payload or {}
            eid = pl.get("entity_id")
            text = pl.get("text") or ""
            if not eid or not text:
                continue
            if not AMENDMENT_PHRASES.search(text):
                continue
            for m in ACT_REF_RE.finditer(text):
                target = registry.get(act_key(m.group(1), m.group(2)))
                if target and target != eid:
                    edges[eid].add(target)
            # Title-based: "Pakistan Penal Code" in amendment text
            lower = text.lower()
            if "pakistan penal code" in lower or "penal code, 1860" in lower:
                ppc = registry.get(act_key("45", "1860"))
                if ppc and ppc != eid:
                    edges[eid].add(ppc)
        if offset is None:
            break
    return edges


def apply_edges(client: QdrantClient, edges: dict[str, set[str]]) -> int:
    """Update all chunks for each entity with amends / amended_by lists."""
    amended_by: dict[str, set[str]] = defaultdict(set)
    for amender, targets in edges.items():
        for target in targets:
            amended_by[target].add(amender)

    updated = 0
    all_entities = set(edges) | set(amended_by)
    for eid in all_entities:
        amends_list = sorted(edges.get(eid, set()))
        amended_by_list = sorted(amended_by.get(eid, set()))
        offset = None
        while True:
            points, offset = client.scroll(
                collection_name=COLLECTION,
                scroll_filter=qm.Filter(
                    must=[qm.FieldCondition(key="entity_id", match=qm.MatchValue(value=eid))]
                ),
                limit=50,
                offset=offset,
                with_payload=True,
                with_vectors=True,
            )
            if not points:
                break
            for p in points:
                payload = dict(p.payload or {})
                payload["amends"] = amends_list
                payload["amended_by"] = amended_by_list
                client.set_payload(
                    collection_name=COLLECTION,
                    payload={
                        "amends": amends_list,
                        "amended_by": amended_by_list,
                    },
                    points=[p.id],
                )
                updated += 1
            if offset is None:
                break
    return updated


def build_registry_from_corpus() -> dict[str, str]:
    """Fallback registry from PDF filenames when Qdrant is sparse."""
    registry: dict[str, str] = {}
    if not CORPUS_DIR.exists():
        return registry
    for path in CORPUS_DIR.glob("*.pdf"):
        try:
            eid = entity_id_from_file(path)
            title = path.stem
            for m in ACT_REF_RE.finditer(title):
                registry[act_key(m.group(1), m.group(2))] = eid
            if "penal code" in title.lower() and "1860" in title:
                registry[act_key("45", "1860")] = eid
        except Exception:
            continue
    return registry


def backfill_cited_by(client: QdrantClient) -> int:
    """Populate cited_by from existing cites edges across all entities."""
    cites_map: dict[str, set[str]] = defaultdict(set)
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=COLLECTION,
            limit=200,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not points:
            break
        for p in points:
            pl = p.payload or {}
            src = pl.get("entity_id")
            if not src:
                continue
            for target in pl.get("cites") or []:
                if target and target != src:
                    cites_map[target].add(src)
        if offset is None:
            break

    updated = 0
    for target, citers in cites_map.items():
        cited_by_list = sorted(citers)
        offset = None
        while True:
            points, offset = client.scroll(
                collection_name=COLLECTION,
                scroll_filter=qm.Filter(
                    must=[qm.FieldCondition(key="entity_id", match=qm.MatchValue(value=target))]
                ),
                limit=50,
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )
            if not points:
                break
            client.set_payload(
                collection_name=COLLECTION,
                payload={"cited_by": cited_by_list},
                points=[p.id for p in points],
            )
            updated += len(points)
            if offset is None:
                break
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description="Link amendment graph edges in Qdrant")
    parser.add_argument("--dry-run", action="store_true", help="Report edges only")
    args = parser.parse_args()

    client = QdrantClient(url=QDRANT_URL)
    registry = build_act_registry(client)
    registry.update(build_registry_from_corpus())
    print(f"Act registry entries: {len(registry)}")

    edges = scan_amendment_edges(client, registry)
    print(f"Amender entities: {len(edges)}")
    for amender, targets in list(edges.items())[:10]:
        print(f"  {amender} amends {targets}")

    if args.dry_run:
        return 0

    n = apply_edges(client, edges)
    print(f"Updated {n} chunk payloads with amends/amended_by")
    cb = backfill_cited_by(client)
    print(f"Backfilled cited_by on {cb} chunks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
