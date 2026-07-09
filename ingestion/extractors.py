from __future__ import annotations

import json
import re
from pathlib import Path

import fitz  # pymupdf

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown", ".json", ".docx"}
SKIP_EXTENSIONS = {
    ".doc",
    ".inp",
    ".inpage",
    ".rtf",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".zip",
    ".rar",
    ".7z",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
}


def is_supported(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_EXTENSIONS


def is_known_skip(path: Path) -> bool:
    return path.suffix.lower() in SKIP_EXTENSIONS


def extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext in {".txt", ".md", ".markdown"}:
        return _extract_plain_text(path)
    if ext == ".json":
        return _extract_json(path)
    if ext == ".docx":
        return _extract_docx(path)
    raise ValueError(f"Unsupported file type: {path.suffix}")


def _extract_pdf(path: Path) -> str:
    doc = fitz.open(path)
    parts: list[str] = []
    try:
        for page in doc:
            parts.append(page.get_text("text"))
    finally:
        doc.close()
    return "\n".join(parts).strip()


def _extract_plain_text(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding).strip()
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace").strip()


def _extract_docx(path: Path) -> str:
    from docx import Document

    doc = Document(path)
    parts = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def _extract_json(path: Path) -> str:
    raw = _extract_plain_text(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    return _json_to_text(data).strip()


def _json_to_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        parts = [_json_to_text(item) for item in value]
        return "\n\n".join(p for p in parts if p)
    if isinstance(value, dict):
        preferred = (
            "text",
            "content",
            "body",
            "markdown",
            "md",
            "description",
            "summary",
            "title",
            "name",
            "section",
            "sections",
            "chunks",
            "paragraphs",
            "articles",
            "clauses",
            "items",
            "data",
            "documents",
            "pages",
        )
        parts: list[str] = []
        for key in preferred:
            if key in value:
                part = _json_to_text(value[key])
                if part:
                    parts.append(part)
        if parts:
            return "\n\n".join(parts)
        return "\n\n".join(
            f"{k}: {_json_to_text(v)}"
            for k, v in value.items()
            if v not in (None, "", [], {})
        )
    return re.sub(r"\s+", " ", str(value)).strip()
