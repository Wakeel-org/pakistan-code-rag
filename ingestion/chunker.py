from __future__ import annotations

import re
from pathlib import Path

import fitz  # pymupdf

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
SECTION_HEADING_RE = re.compile(
    r"(?:^|\n)\s*(?:Section|SECTION|Art\.|Article)\s+(\d+[A-Za-z]?)\s*[-–.:]?\s*",
    re.MULTILINE,
)


def extract_text(path: Path) -> str:
    doc = fitz.open(path)
    parts: list[str] = []
    try:
        for page in doc:
            parts.append(page.get_text("text"))
    finally:
        doc.close()
    return "\n".join(parts).strip()


def chunk_text_by_sections(text: str, max_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Prefer section-boundary splits; fall back to fixed-size chunks."""
    matches = list(SECTION_HEADING_RE.finditer(text))
    if len(matches) < 2:
        return chunk_text(text, chunk_size=max_size, overlap=overlap)

    sections: list[str] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end].strip()
        if not block:
            continue
        if len(block) <= max_size:
            sections.append(block)
        else:
            sections.extend(chunk_text(block, chunk_size=max_size, overlap=overlap))
    return sections if sections else chunk_text(text, chunk_size=max_size, overlap=overlap)


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text)
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = end - overlap
    return chunks


def process_pdf(path: Path, section_aware: bool = True) -> tuple[str, list[str]]:
    text = extract_text(path)
    if section_aware:
        chunks = chunk_text_by_sections(text)
    else:
        chunks = chunk_text(text)
    return text, chunks
