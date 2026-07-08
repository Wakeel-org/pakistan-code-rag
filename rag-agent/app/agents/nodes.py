from __future__ import annotations

import json
from typing import Any

from app.agents.state import AgentState
from app.clients import graph_rag, ollama, qdrant
from app.config import settings
from app.schemas.query import QueryFilters


def _dedupe_evidence(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        cid = item.get("chunk_id") or item.get("entity_id", "")
        if cid in seen:
            continue
        seen.add(cid)
        out.append(item)
    return out


def decompose(state: AgentState) -> dict:
    question = state["question"]
    iteration = state.get("iteration", 0)
    prior = state.get("sub_queries") or []

    if iteration == 0:
        return {
            "sub_queries": [question],
            "filters": state.get("filters"),
            "plan_steps": ["decompose: direct (iter=0)"],
            "iteration": iteration,
        }

    system = (
        "You are a Pakistan legal research planner. Decompose the user question into "
        "2-4 focused search sub-queries for statutes, gazettes, ordinances, or regulations. "
        "Respond with JSON only: "
        '{"sub_queries": ["..."], "doc_type_hint": "act|gazette|ordinance|null", "year_gte": null}'
    )
    extra = ""
    if iteration > 0:
        extra = f"\nPrior sub-queries were insufficient: {prior}. Refine with new angles."

    raw = ollama.chat(
        f"Question: {question}{extra}",
        system=system,
    )
    parsed = ollama.parse_json_block(raw) or {}
    sub_queries = parsed.get("sub_queries") or [question]
    if isinstance(sub_queries, str):
        sub_queries = [sub_queries]

    plan = [f"decompose(iter={iteration}): {sub_queries}"]
    filters = state.get("filters") or QueryFilters()
    if parsed.get("doc_type_hint") and parsed["doc_type_hint"] != "null":
        filters = QueryFilters(
            jurisdiction=filters.jurisdiction,
            doc_type=parsed["doc_type_hint"],
            year_gte=parsed.get("year_gte") or filters.year_gte,
            year_lte=filters.year_lte,
        )

    return {
        "sub_queries": sub_queries[:4],
        "filters": filters,
        "plan_steps": plan,
        "iteration": iteration,
    }


def retrieve_filtered(state: AgentState) -> dict:
    filters = state.get("filters")
    sub_queries = state.get("sub_queries") or [state["question"]]
    evidence: list[dict[str, Any]] = []

    for sq in sub_queries:
        hits = qdrant.search(sq, filters=filters, limit=settings.retrieve_limit)
        evidence.extend(hits)

    evidence = _dedupe_evidence(evidence)
    entity_ids = list(dict.fromkeys(e.get("entity_id") for e in evidence if e.get("entity_id")))

    return {
        "evidence": evidence,
        "entity_ids": entity_ids,
        "plan_steps": [f"retrieve: {len(evidence)} chunks from {len(sub_queries)} sub-queries"],
    }


def graph_expand(state: AgentState) -> dict:
    entity_ids = (state.get("entity_ids") or [])[:8]
    if not entity_ids:
        return {"plan_steps": ["graph_expand: no seeds"], "subgraph": None}

    subgraph = graph_rag.traverse(
        entity_ids,
        edges=["cites", "cited_by", "amended_by", "amends"],
        max_depth=2,
        max_nodes=25,
    )
    new_ids = [n["entity_id"] for n in subgraph.get("nodes", []) if n.get("entity_id")]
    extra = qdrant.get_chunks_by_entity_ids(
        [eid for eid in new_ids if eid not in entity_ids],
        limit_per_entity=2,
    )
    merged = _dedupe_evidence((state.get("evidence") or []) + extra)

    return {
        "evidence": merged,
        "entity_ids": list(dict.fromkeys(entity_ids + new_ids)),
        "subgraph": subgraph,
        "plan_steps": [f"graph_expand: +{len(extra)} chunks, {subgraph.get('node_count', 0)} nodes"],
    }


def rerank(state: AgentState) -> dict:
    evidence = state.get("evidence") or []
    if not evidence:
        return {"reranked": [], "plan_steps": ["rerank: empty"]}

    if len(evidence) <= 6:
        return {
            "reranked": evidence[:10],
            "plan_steps": [f"rerank: skipped LLM ({len(evidence)} chunks)"],
        }

    passages = []
    for i, e in enumerate(evidence[:20]):
        text = (e.get("text") or "")[:600]
        passages.append(
            f"[{i}] entity={e.get('entity_id')} file={e.get('source_file')} "
            f"type={e.get('doc_type')} year={e.get('year')}\n{text}"
        )

    prompt = (
        f"Question: {state['question']}\n\n"
        "Rank passages by relevance to the legal question (Pakistan law). "
        "Return JSON: {\"ranked_indices\": [0,2,1,...]}\n\n"
        + "\n\n".join(passages)
    )
    raw = ollama.chat(prompt, system="Respond with JSON only.")
    parsed = ollama.parse_json_block(raw) or {}
    indices = parsed.get("ranked_indices")
    if not isinstance(indices, list):
        reranked = evidence[:10]
    else:
        reranked = []
        for idx in indices:
            if isinstance(idx, int) and 0 <= idx < len(evidence):
                reranked.append(evidence[idx])
        reranked = reranked[:10] or evidence[:10]

    return {"reranked": reranked, "plan_steps": [f"rerank: top {len(reranked)}"]}


def check_sufficiency(state: AgentState) -> dict:
    reranked = state.get("reranked") or []
    iteration = state.get("iteration", 0)

    doc_types = {r.get("doc_type") for r in reranked if r.get("doc_type")}
    if not reranked:
        sufficient = False
    elif len(reranked) >= 5 and len(doc_types) >= 2 and iteration == 0:
        sufficient = True
    else:
        summary = "\n".join(
            f"- {r.get('title') or r.get('source_file')} ({r.get('doc_type')}, {r.get('year')})"
            for r in reranked[:8]
        )
        raw = ollama.chat(
            f"Question: {state['question']}\n\nEvidence:\n{summary}\n\n"
            "Are key Pakistan statutes/gazettes present to answer? JSON: {\"sufficient\": true|false, \"reason\": \"...\"}",
            system="Respond with JSON only.",
        )
        parsed = ollama.parse_json_block(raw) or {}
        sufficient = bool(parsed.get("sufficient", len(reranked) >= 5))

    return {
        "sufficient": sufficient or iteration >= settings.max_iterations - 1,
        "plan_steps": [f"check_sufficiency: {sufficient} (iter={iteration})"],
    }


def refine_or_answer(state: AgentState) -> dict:
    """Bump iteration when not sufficient."""
    if state.get("sufficient"):
        return {}
    return {"iteration": state.get("iteration", 0) + 1}


def generate_answer(state: AgentState) -> dict:
    reranked = state.get("reranked") or state.get("evidence") or []
    context_parts = []
    citations: list[dict[str, Any]] = []

    for i, e in enumerate(reranked[:10], start=1):
        excerpt = (e.get("text") or "")[:500]
        context_parts.append(
            f"[{i}] entity={e.get('entity_id')} file={e.get('source_file')} "
            f"type={e.get('doc_type')} year={e.get('year')}\n{excerpt}"
        )
        citations.append(
            {
                "number": i,
                "entity_id": e.get("entity_id", ""),
                "source_file": e.get("source_file"),
                "title": e.get("title"),
                "chunk_id": e.get("chunk_id"),
                "doc_type": e.get("doc_type"),
                "year": e.get("year"),
                "excerpt": excerpt[:300],
            }
        )

    prompt = (
        f"Question: {state['question']}\n\n"
        "Using ONLY the numbered sources below, write a legal research memo for Pakistan law.\n"
        "Format (Markdown):\n"
        "## Summary\n"
        "2-4 sentences with citations [1], [2].\n\n"
        "## Key points from sources\n"
        "- Bullet points; each claim must cite [n].\n\n"
        "## Gaps and limits\n"
        "- What the sources do NOT establish; say if evidence is insufficient.\n\n"
        "Rules: cite every factual claim with [1], [2]; do not invent sections or facts; "
        "not legal advice.\n\n"
        + "\n\n---\n\n".join(context_parts)
    )
    answer = ollama.chat(
        prompt,
        system=(
            "You are a Pakistan Code legal research assistant. "
            "Output Markdown with ## headings and bullet lists. "
            "Use inline citations [1], [2] only. Be clear and structured."
        ),
    )

    insufficient = not state.get("sufficient", True)
    reason = ""
    if insufficient:
        steps = state.get("plan_steps") or []
        for s in reversed(steps):
            if "check_sufficiency" in s:
                reason = s
                break

    return {
        "answer": answer,
        "citations": citations,
        "insufficient": insufficient,
        "insufficient_reason": reason,
        "plan_steps": ["generate_answer: done"],
    }


def search_only(state: AgentState) -> dict:
    """Retrieve + rerank without LLM synthesis (Search mode)."""
    reranked = state.get("reranked") or state.get("evidence") or []
    citations: list[dict[str, Any]] = []
    for i, e in enumerate(reranked[:15], start=1):
        citations.append(
            {
                "number": i,
                "entity_id": e.get("entity_id", ""),
                "source_file": e.get("source_file"),
                "title": e.get("title"),
                "chunk_id": e.get("chunk_id"),
                "doc_type": e.get("doc_type"),
                "year": e.get("year"),
                "excerpt": (e.get("text") or "")[:300],
            }
        )
    return {
        "answer": "",
        "citations": citations,
        "plan_steps": [f"search_only: {len(citations)} chunks"],
    }


def route_after_sufficiency(state: AgentState) -> str:
    if state.get("sufficient"):
        return "generate_answer"
    if state.get("iteration", 0) >= settings.max_iterations:
        return "generate_answer"
    return "decompose"
