"""Populate SQLite law-native store from ingested document metadata (Stage 2)."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Any

from metadata import ACT_REF_RE, canonical_act_id, entity_id_from_file

DEFAULT_DB = Path(__file__).resolve().parents[1] / "law_db" / "pk_law.db"


def init_db(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema = (Path(__file__).resolve().parents[1] / "law_db" / "schema.sql").read_text(
        encoding="utf-8"
    )
    conn = sqlite3.connect(str(db_path))
    conn.executescript(schema)
    conn.commit()
    return conn


def upsert_act(conn: sqlite3.Connection, meta: dict[str, Any], path: Path) -> str:
    entity_id = meta.get("entity_id") or entity_id_from_file(path)
    act_id = hashlib.sha256(entity_id.encode()).hexdigest()[:16]
    canonical_ids = meta.get("canonical_act_ids") or []
    canonical = canonical_ids[0] if canonical_ids else None
    if not canonical:
        for m in ACT_REF_RE.finditer(meta.get("title") or path.stem):
            canonical = canonical_act_id(m.group(1), m.group(2))
            break

    conn.execute(
        """
        INSERT INTO acts (id, canonical_act_id, title, act_no, year, doc_type, source_file, entity_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title,
            year=excluded.year,
            canonical_act_id=COALESCE(excluded.canonical_act_id, acts.canonical_act_id)
        """,
        (
            act_id,
            canonical,
            meta.get("title"),
            None,
            meta.get("year"),
            meta.get("doc_type"),
            meta.get("source_file"),
            entity_id,
        ),
    )
    return act_id


def upsert_sections(conn: sqlite3.Connection, act_id: str, chunks: list[str]) -> int:
    import re

    heading_re = re.compile(
        r"(?:Section|SECTION|Art\.|Article)\s+(\d+[A-Za-z]?)",
        re.IGNORECASE,
    )
    count = 0
    for chunk in chunks:
        m = heading_re.search(chunk[:400])
        if not m:
            continue
        sec_no = m.group(1)
        sec_id = hashlib.sha256(f"{act_id}:{sec_no}".encode()).hexdigest()[:16]
        conn.execute(
            """
            INSERT INTO sections (id, act_id, section_number, heading, body_text)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(act_id, section_number) DO UPDATE SET body_text=excluded.body_text
            """,
            (sec_id, act_id, sec_no, m.group(0)[:80], chunk[:8000]),
        )
        count += 1
    return count
