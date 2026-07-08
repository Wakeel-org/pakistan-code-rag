# Final User Acceptance Testing — Production Stack

Use this runbook with your **fully ingested** `pk_legal` collection and **live Ollama** on the host.

## Pre-flight (once)

```powershell
cd G:\LAW
.\scripts\uat_preflight.ps1
```

Expect: `points:` in the hundreds of thousands, all health checks `ok`, header **PRODUCTION** + **LIVE RAG** at http://localhost:8500

Optional automated smoke (API, no browser):

```powershell
.\scripts\uat_smoke.ps1
```

First **Ask** query may take **5–15 minutes** on CPU Ollama. Do not refresh while the loading bar is active.

---

## Test 1 — Ask (synthesize)

1. Open http://localhost:8500/
2. Mode: **Ask (synthesize)**
3. Year from: **2015** (optional)
4. Paste:

```
What ordinances or acts amended the Pakistan Penal Code after 2015? List the main instruments and cite sources.
```

**Pass:** Answer with clickable `[1]`, `[2]`; citation list; clicking `[1]` opens source + PDF; Agent steps visible.

---

## Test 2 — Search (chunks only)

1. Mode: **Search (chunks only)**
2. Same question → **Search**

**Pass:** Ranked chunk list with excerpts (no long essay).

---

## Test 3 — Browse → Research seed

1. **Browse** → doc type **act**, search `penal`
2. Click **Research** on a row

**Pass:** URL `?seed=...`, banner “Opened from corpus”, right panel shows source.

---

## Test 4 — Pin + Pinboard

1. Open source from Test 1 → **Pin** → toast “Pinned…”
2. **Pinboard** → **View in Research**

**Pass:** Research opens with that source loaded.

---

## Test 5 — Graph

1. **Graph** → seed = `entity_id` from a citation
2. Depth 2, all edge types → submit

**Pass:** Node table + SVG edges between nodes.

---

## Test 6 — Compare

From graph row: **Compare**, or `/compare?left=ID&right=ID`

**Pass:** Side-by-side chunk text.

---

## Test 7 — Stream (optional)

**Ask** mode → **Stream** button

**Pass:** Tokens appear incrementally; no “Stream failed”.

---

## More prompts

| Prompt | Filters |
|--------|---------|
| What is qatl-i-amd and the punishment under PPC section 302? | doc type: act |
| Extraordinary gazette notifications 2019 criminal law | doc type: gazette, year 2019 |
| Regulations referencing Pakistan Penal Code | doc type: regulation |

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| DEMO UI | `LEGAL_UI_PROTOTYPE=false`, restart legal-ui |
| Query failed | `docker compose ps`, `curl http://localhost:8000/health`, `ollama list` |
| Slow/hang | Wait; check `docker logs law-rag-agent-service-1 --tail 30` |
| Graph incomplete banner | `python scripts/link_amendments.py` |

Developed by Maj Ahmed Arsalan Rukhsar — not legal advice.
