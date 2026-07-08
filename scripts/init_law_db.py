#!/usr/bin/env python3
"""Initialize Stage 2 SQLite law store from PakLAW PDFs (metadata + section chunks)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))

from chunker import process_pdf  # noqa: E402
from law_store import DEFAULT_DB, init_db, upsert_act, upsert_sections  # noqa: E402
from metadata import build_document_metadata, should_skip  # noqa: E402

CORPUS = Path(__file__).resolve().parents[1] / "PakLAW"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args()

    conn = init_db(args.db)
    count = 0
    for path in sorted(CORPUS.glob("*.pdf"))[: args.limit]:
        if should_skip(path):
            continue
        text, chunks = process_pdf(path, section_aware=True)
        meta = build_document_metadata(path, text[:16000])
        act_id = upsert_act(conn, meta, path)
        upsert_sections(conn, act_id, chunks)
        count += 1
    conn.commit()
    conn.close()
    print(f"Indexed {count} acts into {args.db}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
