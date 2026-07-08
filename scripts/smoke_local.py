#!/usr/bin/env python3
"""Local smoke test without Docker: chunker, metadata, Ollama embed."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))

import httpx
from chunker import process_pdf
from metadata import build_document_metadata, should_skip

OLLAMA = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
EMBED = os.getenv("EMBED_MODEL", "nomic-embed-text:v1.5")


def main() -> int:
    corpus = ROOT / "PakLAW"
    if not corpus.is_dir():
        corpus = ROOT
    pdfs = sorted(corpus.glob("*.pdf"), key=lambda p: p.name.lower())
    pdfs = [p for p in pdfs if not should_skip(p)][:2]
    if not pdfs:
        print("No PDFs found")
        return 1

    for path in pdfs:
        text, chunks = process_pdf(path)
        meta = build_document_metadata(path, text[:5000])
        print(f"OK {path.name}: {len(chunks)} chunks, type={meta['doc_type']}, year={meta['year']}")

    sample = (chunks[0] if chunks else "Pakistan legal text sample")[:200]
    with httpx.Client(timeout=60) as http:
        r = http.post(f"{OLLAMA}/api/embed", json={"model": EMBED, "input": [sample]})
        r.raise_for_status()
        dim = len(r.json()["embeddings"][0])
    print(f"Ollama embed OK (dim={dim})")
    print("Docker stack: run scripts/bootstrap.ps1 when Docker Desktop is running.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
