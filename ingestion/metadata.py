from __future__ import annotations

import hashlib
import re
from pathlib import Path

DOC_TYPES = ("act", "ordinance", "regulation", "gazette", "rule", "unknown")

SKIP_MIN_BYTES = 500
HELPER_PREFIXES = ("_",)

# Gazette filename: 1142(19)Ex Gaz-I.pdf -> year 2019
GAZETTE_YEAR_RE = re.compile(r"\((\d{2})\)")
ACT_REF_RE = re.compile(
    r"(?:Act|Ordinance|Regulation)\s+(?:No\.?\s*)?(\d+)\s+of\s+(\d{4})",
    re.IGNORECASE,
)
SECTION_RE = re.compile(
    r"(?:^|\b)(?:s(?:ection)?\.?\s*|sec\.?\s*|article\s+)(\d+[A-Za-z]?)(?:\s*\([\w\d]+\))?",
    re.IGNORECASE,
)


def extract_section(text: str | None) -> str | None:
    if not text:
        return None
    m = SECTION_RE.search(text[:2000])
    return m.group(1) if m else None


def should_skip(path: Path) -> bool:
    name = path.name
    if any(name.startswith(p) for p in HELPER_PREFIXES):
        return True
    ext = path.suffix.lower()
    if ext in {".txt", ".md", ".markdown", ".json"}:
        return path.stat().st_size < 20
    if ext == ".docx":
        return path.stat().st_size < 100
    return path.stat().st_size < SKIP_MIN_BYTES


def entity_id_from_file(path: Path) -> str:
    stem = path.stem.strip()
    normalized = re.sub(r"\s+", " ", stem.lower())
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def canonical_act_id(act_no: str, year: str) -> str:
    """Stable ID for Act No. X of YYYY — matches link_amendments act_key."""
    key = f"act_{act_no}_{year}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def canonical_act_ids_from_text(text: str) -> list[str]:
    ids: list[str] = []
    for m in ACT_REF_RE.finditer(text):
        ids.append(canonical_act_id(m.group(1), m.group(2)))
    return list(dict.fromkeys(ids))


def infer_doc_type(filename: str, text_sample: str) -> str:
    lower = filename.lower()
    sample = (text_sample or "")[:3000].lower()
    if "gazette" in lower or "gaz-" in lower or "ex gaz" in lower:
        return "gazette"
    if "ordinance" in lower or "ordinance" in sample:
        return "ordinance"
    if "regulation" in lower or "regulation" in sample:
        return "regulation"
    if "rule" in lower and "act" not in lower:
        return "rule"
    if "act" in lower or "act no" in sample or "an act" in sample:
        return "act"
    return "unknown"


def infer_year(filename: str, text_sample: str) -> int | None:
    m = GAZETTE_YEAR_RE.search(filename)
    if m:
        yy = int(m.group(1))
        return 2000 + yy if yy < 70 else 1900 + yy

    for pat in (
        r"\b(19\d{2}|20\d{2})\b",
        r"Act\s+No\.?\s*\d+\s+of\s+(\d{4})",
    ):
        for match in re.finditer(pat, text_sample[:5000] if text_sample else ""):
            groups = match.groups()
            year_str = groups[-1] if groups else match.group(0)
            try:
                y = int(year_str)
                if 1800 <= y <= 2030:
                    return y
            except ValueError:
                continue
    return None


def extract_citation_refs(text: str) -> list[str]:
    """Canonical act IDs from in-text references (resolve to entity_id post-ingest)."""
    return canonical_act_ids_from_text(text)


def build_document_metadata(path: Path, text_sample: str) -> dict:
    entity_id = entity_id_from_file(path)
    title = path.stem.replace("%20", " ").strip()
    doc_type = infer_doc_type(path.name, text_sample)
    year = infer_year(path.name, text_sample)
    cites = extract_citation_refs(text_sample)
    own_canonical: list[str] = []
    for m in ACT_REF_RE.finditer(title + " " + text_sample[:3000]):
        own_canonical.append(canonical_act_id(m.group(1), m.group(2)))

    return {
        "entity_id": entity_id,
        "jurisdiction": "PK",
        "doc_type": doc_type,
        "year": year,
        "authority_level": "federal",
        "title": title,
        "source_file": path.name,
        "file_type": path.suffix.lower().lstrip("."),
        "canonical_act_ids": list(dict.fromkeys(own_canonical)),
        "cites": cites,
        "cited_by": [],
        "amended_by": [],
        "amends": [],
    }
