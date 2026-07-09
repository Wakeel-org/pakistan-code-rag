#!/usr/bin/env python3
"""Batch ingest Pakistan Code PDFs into Qdrant."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from chunker import process_document
from extractors import SUPPORTED_EXTENSIONS, is_known_skip, is_supported
from metadata import build_document_metadata, extract_section, should_skip

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION = os.getenv("QDRANT_COLLECTION", "pk_legal")
CORPUS_DIR = Path(os.getenv("CORPUS_DIR", "/corpus"))
LLM_BACKEND = os.getenv("LLM_BACKEND", "ollama").strip().lower()
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434").rstrip("/")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "http://host.docker.internal:1234/v1").rstrip("/")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "lm-studio")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text:v1.5")
VECTOR_SIZE = int(os.getenv("VECTOR_SIZE", "768"))
CHECKPOINT = Path(os.getenv("CHECKPOINT_FILE", "/tmp/ingest_checkpoint.json"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "16"))


def init_collection(client: QdrantClient) -> None:
    names = [c.name for c in client.get_collections().collections]
    if COLLECTION not in names:
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=qm.VectorParams(size=VECTOR_SIZE, distance=qm.Distance.COSINE),
        )
        for field, schema in [
            ("jurisdiction", qm.PayloadSchemaType.KEYWORD),
            ("doc_type", qm.PayloadSchemaType.KEYWORD),
            ("entity_id", qm.PayloadSchemaType.KEYWORD),
            ("chunk_id", qm.PayloadSchemaType.KEYWORD),
            ("year", qm.PayloadSchemaType.INTEGER),
            ("cites", qm.PayloadSchemaType.KEYWORD),
            ("cited_by", qm.PayloadSchemaType.KEYWORD),
            ("amended_by", qm.PayloadSchemaType.KEYWORD),
            ("amends", qm.PayloadSchemaType.KEYWORD),
        ]:
            try:
                client.create_payload_index(COLLECTION, field, field_schema=schema)
            except Exception:
                pass


def embed_texts(texts: list[str]) -> list[list[float]]:
    with httpx.Client(timeout=120.0) as http:
        if LLM_BACKEND == "openai":
            resp = http.post(
                f"{OPENAI_BASE_URL}/embeddings",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={"model": EMBED_MODEL, "input": texts},
            )
            resp.raise_for_status()
            rows = sorted(resp.json()["data"], key=lambda row: row["index"])
            return [row["embedding"] for row in rows]

        resp = http.post(
            f"{OLLAMA_HOST}/api/embed",
            json={"model": EMBED_MODEL, "input": texts},
        )
        resp.raise_for_status()
        data = resp.json()
        embeddings = data.get("embeddings")
        if embeddings:
            return embeddings
        # older ollama format
        out = []
        for t in texts:
            r = http.post(
                f"{OLLAMA_HOST}/api/embeddings",
                json={"model": EMBED_MODEL, "prompt": t},
            )
            r.raise_for_status()
            out.append(r.json()["embedding"])
        return out


def load_checkpoint() -> set[str]:
    if CHECKPOINT.exists():
        return set(json.loads(CHECKPOINT.read_text(encoding="utf-8")))
    return set()


def save_checkpoint(done: set[str]) -> None:
    CHECKPOINT.write_text(json.dumps(sorted(done)), encoding="utf-8")


def list_documents(corpus: Path, limit: int | None) -> list[Path]:
    docs: list[Path] = []
    skipped_types: dict[str, int] = {}
    for path in sorted(corpus.rglob("*"), key=lambda p: str(p).lower()):
        if not path.is_file():
            continue
        if is_known_skip(path):
            skipped_types[path.suffix.lower()] = skipped_types.get(path.suffix.lower(), 0) + 1
            continue
        if not is_supported(path):
            ext = path.suffix.lower() or "(no ext)"
            skipped_types[ext] = skipped_types.get(ext, 0) + 1
            continue
        if should_skip(path):
            continue
        docs.append(path)
    if skipped_types:
        summary = ", ".join(f"{ext}={count}" for ext, count in sorted(skipped_types.items()))
        print(f"Skipping unsupported file types: {summary}")
    if limit:
        docs = docs[:limit]
    return docs


def upsert_chunks(
    client: QdrantClient,
    meta: dict,
    chunks: list[str],
) -> int:
    if not chunks:
        return 0
    points: list[qm.PointStruct] = []
    for i, chunk in enumerate(chunks):
        chunk_id = f"{meta['entity_id']}:{i}"
        payload = {
            **meta,
            "chunk_id": chunk_id,
            "chunk_index": i,
            "text": chunk,
        }
        sec = extract_section(chunk)
        if sec:
            payload["section"] = sec
        points.append(
            qm.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk_id)),
                vector=[0.0] * VECTOR_SIZE,
                payload=payload,
            )
        )

    for start in range(0, len(points), BATCH_SIZE):
        batch = points[start : start + BATCH_SIZE]
        texts = [p.payload["text"] for p in batch]
        vectors = embed_texts(texts)
        for p, vec in zip(batch, vectors):
            p.vector = vec
        client.upsert(collection_name=COLLECTION, points=batch)

    return len(points)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reset-checkpoint", action="store_true")
    args = parser.parse_args()

    client = QdrantClient(url=QDRANT_URL)
    init_collection(client)

    done = set() if args.reset_checkpoint else load_checkpoint()
    pdfs = list_documents(CORPUS_DIR, args.limit)
    print(f"Ingesting {len(pdfs)} documents from {CORPUS_DIR}")
    print(f"Supported types: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")

    ingested = skipped = failed = 0
    for path in pdfs:
        key = str(path.relative_to(CORPUS_DIR)).replace("\\", "/")
        if key in done:
            skipped += 1
            continue
        try:
            text, chunks = process_document(path)
            if not text or len(text) < 50:
                print(f"  skip (no text): {key}")
                done.add(key)
                continue
            meta = build_document_metadata(path, text[:8000])
            meta["source_file"] = key
            n = upsert_chunks(client, meta, chunks)
            done.add(key)
            ingested += 1
            if ingested % 10 == 0:
                save_checkpoint(done)
                print(f"  progress: {ingested} docs, {n} chunks last")
        except Exception as exc:
            failed += 1
            print(f"  fail {key}: {exc}")
        time.sleep(0.05)

    save_checkpoint(done)
    print(f"Done. ingested={ingested} skipped={skipped} failed={failed}")
    print("Tip: run `python scripts/link_amendments.py` to populate amends/amended_by graph edges.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
