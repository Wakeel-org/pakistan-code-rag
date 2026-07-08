from __future__ import annotations

import re
from typing import Any

SECTION_RE = re.compile(
    r"(?:^|\b)(?:s(?:ection)?\.?\s*|sec\.?\s*|article\s+)(\d+[A-Za-z]?)(?:\s*\([\w\d]+\))?",
    re.IGNORECASE,
)
ACT_NO_RE = re.compile(
    r"(?:Act|Ordinance|Regulation)\s+(?:No\.?\s*)?(\d+)\s+of\s+(\d{4})",
    re.IGNORECASE,
)
GAZETTE_YEAR_RE = re.compile(r"\((\d{2})\)")
SRO_RE = re.compile(r"S\.?\s*R\.?\s*O\.?\s*[\d/]+", re.IGNORECASE)


def _infer_year_from_filename(source_file: str | None) -> int | None:
    if not source_file:
        return None
    m = GAZETTE_YEAR_RE.search(source_file)
    if m:
        yy = int(m.group(1))
        return 2000 + yy if yy < 70 else 1900 + yy
    for match in re.finditer(r"\b(19\d{2}|20\d{2})\b", source_file):
        y = int(match.group(1))
        if 1800 <= y <= 2030:
            return y
    return None


def extract_section(text: str | None) -> str | None:
    if not text:
        return None
    m = SECTION_RE.search(text[:2000])
    return m.group(1) if m else None


def format_pk_citation(
    *,
    entity_id: str,
    title: str | None = None,
    source_file: str | None = None,
    doc_type: str | None = None,
    year: int | None = None,
    excerpt: str | None = None,
    text: str | None = None,
    section: str | None = None,
) -> dict[str, Any]:
    """Return formatted citation string and metadata flags."""
    section = section or extract_section(excerpt or text or "")
    year = year or _infer_year_from_filename(source_file)
    title_clean = (title or source_file or entity_id).replace("%20", " ").strip()
    doc_type = (doc_type or "unknown").lower()
    section_verified = bool(section)

    if doc_type == "gazette":
        sro = None
        if excerpt or text:
            sm = SRO_RE.search((excerpt or "") + (text or ""))
            sro = sm.group(0) if sm else None
        base = "Extraordinary Gazette"
        if sro:
            base = f"{base}, {sro}"
        if year:
            formatted = f"{base} ({year})"
        else:
            formatted = base
    elif doc_type == "ordinance":
        m = ACT_NO_RE.search(title_clean + " " + (excerpt or "")[:500])
        if m:
            formatted = f"Ordinance No. {m.group(1)} of {m.group(2)}"
        elif year:
            formatted = f"{title_clean} ({year})"
        else:
            formatted = title_clean
        if section:
            formatted += f", s. {section}"
    elif doc_type in ("act", "regulation", "rule"):
        if year:
            formatted = f"{title_clean} ({year})"
        else:
            formatted = title_clean
        if section:
            formatted += f", s. {section}"
    else:
        if year:
            formatted = f"{title_clean} ({year})"
        else:
            formatted = title_clean
        if section:
            formatted += f", s. {section}"

    short = formatted
    if len(short) > 120:
        short = short[:117] + "..."

    return {
        "formatted_citation": formatted,
        "short_citation": short,
        "section": section,
        "section_verified": section_verified,
        "year": year,
        "doc_type": doc_type,
    }


def enrich_citation(citation: dict[str, Any], doc_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    meta = doc_meta or {}
    fmt = format_pk_citation(
        entity_id=citation.get("entity_id", ""),
        title=citation.get("title") or meta.get("title"),
        source_file=citation.get("source_file") or meta.get("source_file"),
        doc_type=citation.get("doc_type") or meta.get("doc_type"),
        year=citation.get("year") or meta.get("year"),
        excerpt=citation.get("excerpt"),
        text=citation.get("text") or meta.get("text"),
    )
    return {**citation, **fmt}
