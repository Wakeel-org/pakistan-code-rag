# Pakistan Code — Agentic / Graph RAG

Harvey-style legal research stack for the Pakistan Code corpus: multi-step LangGraph agents, metadata-filtered vector retrieval, graph-aware citation traversal, and a military-aesthetic research UI.

**Developed by:** Maj Ahmed Arsalan Rukhsar

> **Disclaimer:** This system is for informational and research purposes only. Generated answers are not legal advice. Always verify citations against official gazettes, acts, and court records.

## Quick start

```powershell
# 1. Clone and configure
git clone https://github.com/spyderps05/pakistan-code-rag.git
cd pakistan-code-rag
copy .env.example .env
# Edit .env for your Ollama host and models

# 2. Place PDF corpus (see PakLAW/README.md)
# Download Pakistan Code PDFs into PakLAW/

# 3. Bootstrap the stack
.\scripts\bootstrap.ps1
```

Open the Legal Research UI at http://localhost:8500 · API docs at http://localhost:8000/docs

## Architecture

```
User / Client
      │
      ▼ POST /query
┌─────────────────────┐
│  rag-agent-service  │  :8000  — LangGraph planner, re-rank, answer
└─────────┬───────────┘
          │
    ┌─────┼─────┬─────────────────┐
    ▼     ▼     ▼                 ▼
 Qdrant  Graph   Ollama (host)
 :6333   :8080   :11434
```

| Service | Port | Purpose |
|---------|------|---------|
| `legal-ui` | 8500 | Web research workspace |
| `rag-agent-service` | 8000 | Agentic RAG API |
| `graph-rag-service` | 8080 | Citation graph traversal |
| `qdrant` | 6333 | Vector store |

## Project layout

| Path | Description |
|------|-------------|
| `rag-agent/` | LangGraph query planner and answer synthesis |
| `graph-rag-service/` | Citation graph (cites, cited_by, amended_by) |
| `legal-ui/` | FastAPI + HTMX research UI |
| `ingestion/` | PDF chunking and Qdrant indexing |
| `PakLAW/` | Pakistan Code PDF corpus (not in repo — see README there) |
| `scripts/` | Bootstrap, UAT, eval, and dev helpers |
| `law_db/` | SQL schema for structured law store (stage 2) |

## Documentation

- **[Full RAG documentation](README-RAG.md)** — API reference, env vars, ingestion, troubleshooting
- **[Legal UI](legal-ui/README.md)** — Prototype mode and dev workflow
- **[UAT runbook](UAT.md)** — Production acceptance testing
- **[Future work](futurework.md)** — Stage 2 structured law store notes

## Prerequisites

- Docker Desktop (Windows) or Docker Engine
- [Ollama](https://ollama.com/) on the host with chat + embedding models (see `.env.example`)
- Pakistan Code PDFs in `PakLAW/` (see `PakLAW/README.md`)

## License

Corpus content remains subject to the terms and accuracy of source publications at [pakistancode.gov.pk](https://pakistancode.gov.pk/). Application code is provided as-is for research use.
