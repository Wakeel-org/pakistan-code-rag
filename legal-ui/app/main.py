from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.citations.pk_formatter import enrich_citation, format_pk_citation
from app.clients import graph_rag, qdrant_store, rag
from app.config import settings
from app.services import export as export_svc
from app.services import mock_data
from app.templating import format_answer_html, link_citations_in_answer
from app.workspace import store as workspace

# Env overrides (Docker injects these)
if os.getenv("PROTOTYPE_MODE", "").lower() in ("1", "true", "yes"):
    settings.prototype_mode = True
if os.getenv("LIVE_QUERIES", "").lower() in ("0", "false", "no"):
    settings.live_queries = False
elif os.getenv("LIVE_QUERIES", "").lower() in ("1", "true", "yes"):
    settings.live_queries = True

BASE_DIR = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.filters["link_citations"] = link_citations_in_answer
templates.env.filters["format_answer"] = format_answer_html
templates.env.auto_reload = os.getenv("DEV_RELOAD", "").lower() in ("1", "true", "yes")

app = FastAPI(title="Pakistan Code Legal UI", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def _ctx(request: Request, **extra: Any) -> dict[str, Any]:
    return {
        "prototype_mode": settings.prototype_mode,
        "live_queries": settings.live_queries,
        **extra,
    }


def _render(request: Request, name: str, **context: Any) -> HTMLResponse:
    """Starlette 1.x: TemplateResponse(request, name, context)."""
    return templates.TemplateResponse(request, name, _ctx(request, **context))


def _enrich_result(data: dict[str, Any]) -> dict[str, Any]:
    citations = []
    for c in data.get("citations") or []:
        if isinstance(c, dict):
            citations.append(enrich_citation(c))
        else:
            citations.append(c)
    data["citations"] = citations
    return data


def _resolve_source(
    entity_id: str,
    chunk_id: str = "",
    matter_id: str = "",
) -> dict[str, Any] | None:
    """Build source panel dict for an entity (prototype or live Qdrant)."""
    if settings.prototype_mode:
        data = mock_data.mock_query_response()
        cite = next((c for c in data["citations"] if c["entity_id"] == entity_id), None)
        if not cite:
            cite = data["citations"][0] if data.get("citations") else None
        if not cite:
            return None
        return {**enrich_citation(cite), "pdf_url": f"/documents/{entity_id}/pdf"}

    chunk = None
    if chunk_id:
        chunk = qdrant_store.get_chunk_by_id(chunk_id)
    if not chunk:
        chunks = qdrant_store.scroll_entity_chunks(entity_id, limit=1)
        chunk = chunks[0] if chunks else None
    if not chunk:
        return None
    fmt = format_pk_citation(
        entity_id=entity_id,
        title=chunk.get("title"),
        source_file=chunk.get("source_file"),
        doc_type=chunk.get("doc_type"),
        year=chunk.get("year"),
        excerpt=chunk.get("text"),
        text=chunk.get("text"),
    )
    return {
        "entity_id": entity_id,
        "chunk_id": chunk.get("chunk_id"),
        "source_file": chunk.get("source_file"),
        "title": chunk.get("title"),
        "excerpt": (chunk.get("text") or "")[:600],
        "pdf_url": f"/documents/{entity_id}/pdf?chunk_id={chunk.get('chunk_id', '')}",
        "matter_id": matter_id or workspace.DEFAULT_MATTER_ID,
        **fmt,
    }


def _resolve_pdf_path(source_file: str) -> Path | None:
    if not source_file:
        return None
    name = unquote(source_file)
    path = settings.corpus_dir / name
    if path.exists():
        return path
    # try fuzzy match
    stem = Path(name).stem.lower()
    for p in settings.corpus_dir.glob("*.pdf"):
        if p.stem.lower() == stem or stem in p.name.lower():
            return p
    return None


@app.on_event("startup")
def startup() -> None:
    workspace.ensure_default_matter()


@app.get("/", response_class=HTMLResponse)
def research_page(
    request: Request,
    matter_id: str | None = None,
    seed: str | None = None,
    chunk_id: str = "",
) -> HTMLResponse:
    mid = matter_id or workspace.DEFAULT_MATTER_ID
    matter = workspace.load_matter(mid)
    result = None
    if settings.prototype_mode and not request.query_params.get("empty") and not seed:
        result = mock_data.mock_query_response()
    source = None
    seed_hint = ""
    if seed:
        source = _resolve_source(seed, chunk_id=chunk_id, matter_id=mid)
        if source:
            seed_hint = source.get("formatted_citation") or seed
    return _render(
        request,
        "research.html",
        active="research",
        result=result,
        filters={},
        question="",
        current_matter=matter,
        source=source,
        seed=seed,
        seed_hint=seed_hint,
    )


@app.post("/research/query", response_class=HTMLResponse)
async def research_query(
    request: Request,
    question: str = Form(...),
    doc_type: str = Form(""),
    year_gte: str = Form(""),
    year_lte: str = Form(""),
    matter_id: str = Form(""),
    mode: str = Form("ask"),
) -> HTMLResponse:
    filters: dict[str, Any] = {"jurisdiction": "PK"}
    if doc_type:
        filters["doc_type"] = doc_type
    if year_gte.isdigit():
        filters["year_gte"] = int(year_gte)
    if year_lte.isdigit():
        filters["year_lte"] = int(year_lte)

    try:
        if mode == "search":
            if settings.live_queries:
                result = _enrich_result(rag.search_rag(question, filters))
            else:
                result = mock_data.mock_search_response()
        elif settings.live_queries:
            result = _enrich_result(rag.query_rag(question, filters))
        else:
            result = mock_data.mock_query_response()
    except Exception as exc:
        return _render(request, "partials/query_error.html", error=str(exc))

    mid = matter_id or workspace.DEFAULT_MATTER_ID
    if mode != "search":
        workspace.add_query(
            mid,
            question,
            filters,
            result.get("answer", ""),
            result.get("citations", []),
        )

    return _render(request, "partials/answer_panel.html", result=result, mode=mode)


@app.post("/research/stream")
async def research_stream(
    question: str = Form(...),
    doc_type: str = Form(""),
    year_gte: str = Form(""),
    year_lte: str = Form(""),
    matter_id: str = Form(""),
    mode: str = Form("ask"),
) -> StreamingResponse:
    if mode != "ask":
        raise HTTPException(400, "Streaming requires Ask mode")
    filters: dict[str, Any] = {"jurisdiction": "PK"}
    if doc_type:
        filters["doc_type"] = doc_type
    if year_gte.isdigit():
        filters["year_gte"] = int(year_gte)
    if year_lte.isdigit():
        filters["year_lte"] = int(year_lte)

    import httpx

    body = {"question": question, "filters": filters}

    async def proxy():
        if not settings.live_queries:
            yield 'data: {"type":"error","message":"LIVE_QUERIES disabled"}\n\n'
            return
        url = f"{settings.rag_agent_url.rstrip('/')}/query/stream"
        async with httpx.AsyncClient(timeout=settings.query_timeout_sec) as client:
            async with client.stream("POST", url, json=body) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes():
                    yield chunk.decode("utf-8", errors="replace")

    return StreamingResponse(proxy(), media_type="text/event-stream")


@app.get("/source/{entity_id}", response_class=HTMLResponse)
def source_panel(
    request: Request,
    entity_id: str,
    chunk_id: str = "",
    matter_id: str = "",
    compare_right: str = "",
) -> HTMLResponse:
    source = _resolve_source(entity_id, chunk_id=chunk_id, matter_id=matter_id)
    if not source:
        raise HTTPException(404, "Entity not found")
    return _render(
        request,
        "partials/source_panel.html",
        source=source,
        matter_id=matter_id or workspace.DEFAULT_MATTER_ID,
        compare_right=compare_right,
    )


@app.get("/browse", response_class=HTMLResponse)
def browse_page(
    request: Request,
    q: str = "",
    doc_type: str = "",
    year_gte: str = "",
    year_lte: str = "",
) -> HTMLResponse:
    yg = int(year_gte) if year_gte.isdigit() else None
    yl = int(year_lte) if year_lte.isdigit() else None
    if settings.prototype_mode:
        documents, total = mock_data.mock_documents()
        if q:
            documents = [
                d
                for d in documents
                if q.lower() in (d.get("title") or "").lower()
                or q.lower() in (d.get("source_file") or "").lower()
            ]
        if doc_type:
            documents = [d for d in documents if d.get("doc_type") == doc_type]
    else:
        documents, total = qdrant_store.browse_documents(
            q=q or None,
            doc_type=doc_type or None,
            year_gte=yg,
            year_lte=yl,
        )
    return _render(
        request,
        "browse.html",
        active="browse",
        documents=documents,
        total=total,
        q=q,
        doc_type=doc_type,
        year_gte=yg,
        year_lte=yl,
    )


@app.get("/graph", response_class=HTMLResponse)
def graph_page(
    request: Request,
    seed: str = "",
    depth: int = 2,
    edges: list[str] | None = Query(None),
) -> HTMLResponse:
    selected = edges or ["cites", "cited_by", "amended_by", "amends"]
    subgraph = None
    amendment_incomplete = True
    if seed:
        if settings.prototype_mode:
            subgraph = mock_data.mock_subgraph()
            amendment_incomplete = False
        else:
            try:
                subgraph = graph_rag.traverse([seed], edges=selected, max_depth=depth)
                nodes = subgraph.get("nodes") or []
                amendment_incomplete = not any(
                    (n.get("amended_by") or n.get("amends")) for n in nodes
                )
            except Exception:
                subgraph = None
    return _render(
        request,
        "graph.html",
        active="graph",
        seed=seed,
        depth=depth,
        selected_edges=selected,
        subgraph=subgraph,
        amendment_data_incomplete=amendment_incomplete,
    )


@app.get("/graph/partial/{entity_id}", response_class=HTMLResponse)
def graph_partial(request: Request, entity_id: str, depth: int = 1) -> HTMLResponse:
    if settings.prototype_mode:
        subgraph = mock_data.mock_subgraph()
    else:
        try:
            subgraph = graph_rag.traverse(
                [entity_id],
                edges=["amended_by", "amends", "cites"],
                max_depth=depth,
                max_nodes=20,
            )
        except Exception:
            subgraph = {"nodes": [], "edges": [], "node_count": 0}
    return _render(
        request,
        "partials/graph_view.html",
        subgraph=subgraph,
        seed=entity_id,
        amendment_data_incomplete=False,
    )


@app.get("/matters", response_class=HTMLResponse)
def matters_list(request: Request, matter_id: str = "") -> HTMLResponse:
    workspace.ensure_default_matter()
    matters = workspace.load_index()
    current = workspace.load_matter(matter_id) if matter_id else None
    if not current and matters:
        current = workspace.load_matter(matters[0]["id"])
    if settings.prototype_mode and not current:
        current = mock_data.mock_matter()
    return _render(request, "matters.html", active="matters", matters=matters, current=current)


@app.post("/matters")
def matters_create(title: str = Form(...)) -> Response:
    matter = workspace.create_matter(title)
    from fastapi.responses import RedirectResponse

    return RedirectResponse(f"/matters?matter_id={matter['id']}", status_code=303)


@app.get("/matters/{matter_id}", response_class=HTMLResponse)
def matter_detail(request: Request, matter_id: str) -> HTMLResponse:
    current = workspace.load_matter(matter_id)
    if not current and settings.prototype_mode:
        current = mock_data.mock_matter()
    if not current:
        raise HTTPException(404, "Matter not found")
    return _render(
        request,
        "matters.html",
        active="matters",
        matters=workspace.load_index(),
        current=current,
    )


@app.post("/matters/{matter_id}/pins")
def pin_citation(
    request: Request,
    matter_id: str,
    entity_id: str = Form(...),
    chunk_id: str = Form(""),
    formatted_citation: str = Form(""),
    excerpt: str = Form(""),
):
    if not formatted_citation:
        fmt = format_pk_citation(entity_id=entity_id, excerpt=excerpt)
        formatted_citation = fmt["formatted_citation"]
    workspace.add_pin(
        matter_id,
        entity_id=entity_id,
        chunk_id=chunk_id,
        formatted_citation=formatted_citation,
        excerpt=excerpt,
    )
    if request.headers.get("HX-Request"):
        return _render(
            request,
            "partials/pin_toast.html",
            message=f"Pinned to matter ({matter_id[:8]}…)",
        )
    from fastapi.responses import RedirectResponse

    return RedirectResponse(f"/matters/{matter_id}", status_code=303)


@app.post("/matters/{matter_id}/pins/{pin_id}/delete")
def delete_pin(matter_id: str, pin_id: str) -> Response:
    workspace.remove_pin(matter_id, pin_id)
    from fastapi.responses import RedirectResponse

    return RedirectResponse(f"/matters/{matter_id}", status_code=303)


@app.get("/pinboard", response_class=HTMLResponse)
def pinboard_page(request: Request, matter_id: str = "") -> HTMLResponse:
    pins = workspace.all_pins(matter_id or None)
    if settings.prototype_mode and not pins:
        m = mock_data.mock_matter()
        pins = [
            {**p, "matter_id": m["id"], "matter_title": m["title"]}
            for p in m.get("pins", [])
        ]
    return _render(
        request,
        "pinboard.html",
        active="pinboard",
        pins=pins,
        matters=workspace.load_index(),
        matter_id=matter_id,
    )


@app.get("/export/preview", response_class=HTMLResponse)
def export_preview(request: Request, matter_id: str = "") -> HTMLResponse:
    mid = matter_id or workspace.DEFAULT_MATTER_ID
    memo = export_svc.build_memo_data(mid)
    if settings.prototype_mode and not memo.get("pins"):
        memo["pins"] = mock_data.mock_matter().get("pins", [])
        memo["title"] = "Research Memo — PPC Amendments Post-2015"
        memo["question"] = "What ordinances amended the Pakistan Penal Code after 2015?"
        memo["answer"] = mock_data.mock_query_response().get("answer", "")[:500]
    return _render(
        request,
        "export_preview.html",
        active="export",
        memo=memo,
        matter_id=mid,
        matters=workspace.load_index(),
    )


@app.get("/export/memo.docx")
def export_memo_docx(matter_id: str = workspace.DEFAULT_MATTER_ID) -> Response:
    data = export_svc.export_docx(matter_id)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="memo-{matter_id}.docx"'},
    )


@app.get("/export/memo.pdf")
def export_memo_pdf(matter_id: str = workspace.DEFAULT_MATTER_ID) -> Response:
    data = export_svc.export_pdf(matter_id)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="memo-{matter_id}.pdf"'},
    )


@app.get("/documents/{entity_id}/pdf")
def serve_pdf(entity_id: str, chunk_id: str = "") -> FileResponse:
    if settings.prototype_mode:
        # return placeholder or first available pdf
        pdfs = list(settings.corpus_dir.glob("*.pdf"))
        if pdfs:
            return FileResponse(pdfs[0], media_type="application/pdf")
        raise HTTPException(404, "No PDF in corpus (prototype)")

    chunks = qdrant_store.scroll_entity_chunks(entity_id, limit=1)
    if not chunks:
        raise HTTPException(404, "Document not found")
    source_file = chunks[0].get("source_file")
    path = _resolve_pdf_path(source_file or "")
    if not path:
        raise HTTPException(404, f"PDF not found: {source_file}")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@app.get("/chunks/{chunk_id}")
def get_chunk(chunk_id: str) -> dict[str, Any]:
    if settings.prototype_mode:
        return {"chunk_id": chunk_id, "text": "Prototype chunk text."}
    chunk = qdrant_store.get_chunk_by_id(chunk_id)
    if not chunk:
        raise HTTPException(404, "Chunk not found")
    return chunk


@app.get("/compare", response_class=HTMLResponse)
def compare_page(
    request: Request,
    left: str = "",
    right: str = "",
) -> HTMLResponse:
    left_doc = right_doc = None
    timeline: list[dict[str, Any]] = []
    amendment_incomplete = True

    if left and right:
        if settings.prototype_mode:
            docs, _ = mock_data.mock_documents()
            left_doc = {
                "title": "Pakistan Penal Code 1860",
                "year": 1860,
                "doc_type": "act",
                "chunks": [{"text": "Section 302. Whoever commits qatl-i-amd..." * 3}],
            }
            right_doc = {
                "title": "Criminal Law Amendment Ordinance 2017",
                "year": 2017,
                "doc_type": "ordinance",
                "chunks": [{"text": "Section 5. Amendment of Pakistan Penal Code..." * 3}],
            }
            timeline = [
                {"year": 2017, "title": "Criminal Law Amendment Ordinance 2017", "edge": "amends"},
                {"year": 2019, "title": "1142(19)Ex Gaz-I", "edge": "amends"},
            ]
            amendment_incomplete = False
        else:
            left_chunks = qdrant_store.scroll_entity_chunks(left, limit=15)
            right_chunks = qdrant_store.scroll_entity_chunks(right, limit=15)
            if left_chunks:
                left_doc = {
                    "title": left_chunks[0].get("title"),
                    "year": left_chunks[0].get("year"),
                    "doc_type": left_chunks[0].get("doc_type"),
                    "chunks": [{"text": c.get("text", "")} for c in left_chunks],
                }
            if right_chunks:
                right_doc = {
                    "title": right_chunks[0].get("title"),
                    "year": right_chunks[0].get("year"),
                    "doc_type": right_chunks[0].get("doc_type"),
                    "chunks": [{"text": c.get("text", "")} for c in right_chunks],
                }
            try:
                sub = graph_rag.traverse([left], edges=["amended_by", "amends"], max_depth=2)
                for node in sub.get("nodes") or []:
                    if node.get("entity_id") != left:
                        timeline.append(
                            {
                                "year": node.get("year"),
                                "title": node.get("title"),
                                "edge": "related",
                            }
                        )
                amendment_incomplete = len(timeline) == 0
            except Exception:
                pass

    return _render(
        request,
        "compare.html",
        active="compare",
        left=left,
        right=right,
        left_doc=left_doc,
        right_doc=right_doc,
        timeline=timeline,
        amendment_data_incomplete=amendment_incomplete,
    )


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "prototype_mode": settings.prototype_mode,
        "live_queries": settings.live_queries,
        "rag_agent": settings.rag_agent_url,
        "workspace": str(settings.workspace_dir),
    }
