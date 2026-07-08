# Pakistan Code Legal Research UI

Military-aesthetic web UI (FastAPI + Jinja + HTMX) for the Pakistan Code RAG stack.

## Quick start — prototype (mock data)

```powershell
cd G:\LAW\legal-ui
pip install -r requirements.txt
$env:PROTOTYPE_MODE = "true"
python prototype.py
```

Open http://localhost:8500

## Development (live reload — no rebuild)

Edit templates, CSS, or Python and refresh the browser. Use your `.env` (Ollama, models).

```powershell
cd G:\LAW
.\scripts\dev.ps1
```

Or:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

Open http://localhost:8500 — uvicorn `--reload` picks up changes to `app/`, `templates/`, and `static/`.

## Production (Docker) — full corpus

Ensure ingestion is complete (`points_count` in the hundreds of thousands), then:

```powershell
cd G:\LAW
# .env should have LEGAL_UI_PROTOTYPE=false
docker compose up -d qdrant graph-rag-service rag-agent-service legal-ui
```

Open http://localhost:8500 — header shows **PRODUCTION** + **LIVE RAG**. No mock answers on page load; use **Ask** for real retrieval.

Set `LEGAL_UI_PROTOTYPE=true` in `.env` only for fixture-only demo mode.

## Post-ingest: amendment graph

```powershell
$env:QDRANT_URL = "http://localhost:6333"
pip install "qdrant-client>=1.12.0,<1.13.0"
python scripts/link_amendments.py
```

## Workspace

Saved matters and pinboard data: `G:\LAW\workspace\` (JSON files).

## Production UAT (real corpus)

After ingest completes, follow **[UAT.md](../UAT.md)** and run:

```powershell
cd G:\LAW
.\scripts\uat_preflight.ps1
.\scripts\uat_smoke.ps1
```

Open http://localhost:8500 — confirm **PRODUCTION** + **LIVE RAG**, then use the copy-paste prompts in UAT.md.
