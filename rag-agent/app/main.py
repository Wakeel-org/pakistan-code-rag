from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from app.agents.graph import agent_graph
from app.agents.search_graph import search_graph
from app.agents import nodes as agent_nodes
from app.config import settings
from app.schemas.query import Citation, QueryRequest, QueryResponse, SearchResponse

app = FastAPI(title="Pakistan Code RAG Agent", version="1.0.0")


def _citations_from_result(result: dict[str, Any]) -> list[Citation]:
    return [
        Citation(**c) if isinstance(c, dict) else c
        for c in (result.get("citations") or [])
    ]


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "collection": settings.qdrant_collection,
        "llm_backend": settings.llm_backend,
        "ollama": settings.ollama_host,
        "openai_base_url": settings.openai_base_url,
        "graph_rag": settings.graph_rag_url,
        "embed_model": settings.embed_model,
    }


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    initial = {
        "question": req.question,
        "filters": req.filters,
        "iteration": 0,
        "plan_steps": [],
        "evidence": [],
    }
    try:
        result = agent_graph.invoke(initial)
    except Exception as exc:
        raise HTTPException(503, f"Agent pipeline failed: {exc}") from exc

    return QueryResponse(
        answer=result.get("answer") or "No answer generated.",
        citations=_citations_from_result(result),
        plan=result.get("plan_steps") or [],
        evidence_count=len(result.get("reranked") or result.get("evidence") or []),
        iterations=result.get("iteration", 0) + 1,
        subgraph=result.get("subgraph"),
        insufficient=bool(result.get("insufficient")),
        insufficient_reason=result.get("insufficient_reason"),
    )


@app.post("/search", response_model=SearchResponse)
def search(req: QueryRequest) -> SearchResponse:
    initial = {
        "question": req.question,
        "filters": req.filters,
        "iteration": 0,
        "plan_steps": [],
        "evidence": [],
    }
    try:
        result = search_graph.invoke(initial)
    except Exception as exc:
        raise HTTPException(503, f"Search pipeline failed: {exc}") from exc

    return SearchResponse(
        citations=_citations_from_result(result),
        plan=result.get("plan_steps") or [],
        evidence_count=len(result.get("reranked") or result.get("evidence") or []),
        subgraph=result.get("subgraph"),
    )


@app.post("/query/stream")
def query_stream(req: QueryRequest) -> StreamingResponse:
    """SSE stream: runs pipeline then streams answer tokens."""

    def event_stream():
        initial = {
            "question": req.question,
            "filters": req.filters,
            "iteration": 0,
            "plan_steps": [],
            "evidence": [],
        }
        try:
            state = dict(initial)
            for step in (
                "decompose",
                "retrieve_filtered",
                "graph_expand",
                "rerank",
                "check_sufficiency",
            ):
                update = getattr(agent_nodes, step)(state)
                state.update(update)
            if not state.get("sufficient") and state.get("iteration", 0) < settings.max_iterations:
                state["iteration"] = state.get("iteration", 0) + 1
                for step in ("decompose", "retrieve_filtered", "graph_expand", "rerank", "check_sufficiency"):
                    update = getattr(agent_nodes, step)(state)
                    state.update(update)

            meta = {
                "citations": state.get("reranked") or state.get("evidence") or [],
                "plan": state.get("plan_steps") or [],
                "evidence_count": len(state.get("reranked") or []),
            }
            yield f"data: {json.dumps({'type': 'meta', **meta})}\n\n"

            gen = agent_nodes.generate_answer(state)
            state.update(gen)
            reranked = state.get("reranked") or state.get("evidence") or []
            context_parts = []
            for i, e in enumerate(reranked[:10], start=1):
                excerpt = (e.get("text") or "")[:500]
                context_parts.append(
                    f"[{i}] entity={e.get('entity_id')} file={e.get('source_file')}\n{excerpt}"
                )
            prompt = (
                f"Question: {req.question}\n\n"
                "Using ONLY numbered sources, answer with inline [1], [2] citations.\n\n"
                + "\n\n---\n\n".join(context_parts)
            )
            from app.clients import ollama

            for token in ollama.chat_stream(
                prompt,
                system="Pakistan Code legal research assistant. Cite [1], [2]. Not legal advice.",
            ):
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"

            yield f"data: {json.dumps({'type': 'done', 'citations': gen.get('citations', [])})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/plan")
def plan_debug(req: QueryRequest) -> dict:
    """Debug endpoint: run pipeline and return full state."""
    initial = {
        "question": req.question,
        "filters": req.filters,
        "iteration": 0,
        "plan_steps": [],
        "evidence": [],
    }
    return agent_graph.invoke(initial)
