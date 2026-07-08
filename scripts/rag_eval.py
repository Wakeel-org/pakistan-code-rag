#!/usr/bin/env python3
"""
RAG evaluation harness (faithfulness / citation presence).
Run against live stack: RAG_AGENT_URL=http://localhost:8000 python scripts/rag_eval.py
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import httpx

RAG_URL = os.getenv("RAG_AGENT_URL", "http://localhost:8000").rstrip("/")
FIXTURES = Path(__file__).resolve().parents[1] / "legal-ui" / "mock" / "fixtures"
CITE_RE = re.compile(r"\[(\d{1,2})\]")
PASS_THRESHOLD = float(os.getenv("RAG_EVAL_THRESHOLD", "0.7"))


def load_golden() -> list[dict]:
    path = FIXTURES / "eval_questions.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return [
        {
            "question": "What ordinances amended the Pakistan Penal Code after 2015?",
            "filters": {"year_gte": 2015, "jurisdiction": "PK"},
            "min_citations": 2,
        },
    ]


def score_case(data: dict, spec: dict) -> dict:
    answer = data.get("answer") or ""
    citations = data.get("citations") or []
    cited_nums = {int(m.group(1)) for m in CITE_RE.finditer(answer)}
    valid_nums = set(range(1, len(citations) + 1))
    orphan = cited_nums - valid_nums
    has_citations = len(citations) >= spec.get("min_citations", 1)
    cites_in_answer = len(cited_nums) > 0
    faithfulness = 1.0 if (not orphan and cites_in_answer and has_citations) else 0.0
    if not answer.strip():
        faithfulness = 0.0
    return {
        "faithfulness": faithfulness,
        "citation_count": len(citations),
        "markers_in_answer": len(cited_nums),
        "orphan_markers": sorted(orphan),
    }


def main() -> int:
    cases = load_golden()
    results = []
    with httpx.Client(timeout=600.0) as client:
        for spec in cases:
            body = {"question": spec["question"], "filters": spec.get("filters")}
            try:
                resp = client.post(f"{RAG_URL}/query", json=body)
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                results.append({"question": spec["question"], "error": str(exc), "faithfulness": 0.0})
                continue
            s = score_case(data, spec)
            results.append({"question": spec["question"], **s})

    if not results:
        print("No eval cases")
        return 1

    avg = sum(r.get("faithfulness", 0) for r in results) / len(results)
    print(json.dumps({"average_faithfulness": avg, "cases": results}, indent=2))
    if avg < PASS_THRESHOLD:
        print(f"FAIL: average {avg:.2f} < {PASS_THRESHOLD}")
        return 1
    print(f"PASS: average faithfulness {avg:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
