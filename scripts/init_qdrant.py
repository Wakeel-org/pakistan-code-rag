#!/usr/bin/env python3
"""Create pk_legal Qdrant collection with payload indexes for Pakistan Code RAG."""
from __future__ import annotations

import os
import sys

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION = os.getenv("QDRANT_COLLECTION", "pk_legal")
VECTOR_SIZE = int(os.getenv("VECTOR_SIZE", "768"))  # nomic-embed-text default


def main() -> int:
    client = QdrantClient(url=QDRANT_URL)
    names = [c.name for c in client.get_collections().collections]

    if COLLECTION in names:
        print(f"Collection '{COLLECTION}' already exists — ensuring indexes.")
    else:
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=qm.VectorParams(size=VECTOR_SIZE, distance=qm.Distance.COSINE),
        )
        print(f"Created collection '{COLLECTION}' (dim={VECTOR_SIZE}).")

    keyword_fields = ("jurisdiction", "doc_type", "entity_id", "chunk_id", "source_file", "title")
    int_fields = ("year",)
    list_fields = ("cites", "cited_by", "amended_by", "amends", "canonical_act_ids")

    for field in keyword_fields:
        client.create_payload_index(
            collection_name=COLLECTION,
            field_name=field,
            field_schema=qm.PayloadSchemaType.KEYWORD,
        )
        print(f"  index: {field} (keyword)")

    for field in int_fields:
        client.create_payload_index(
            collection_name=COLLECTION,
            field_name=field,
            field_schema=qm.PayloadSchemaType.INTEGER,
        )
        print(f"  index: {field} (integer)")

    for field in list_fields:
        try:
            client.create_payload_index(
                collection_name=COLLECTION,
                field_name=field,
                field_schema=qm.PayloadSchemaType.KEYWORD,
            )
            print(f"  index: {field} (keyword list)")
        except Exception as exc:
            print(f"  index {field} skipped: {exc}")

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
