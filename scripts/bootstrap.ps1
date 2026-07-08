# Harvey-style RAG bootstrap for Pakistan Code corpus
param(
    [int]$IngestLimit = 100
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "=== 1. Build images ==="
docker compose build

Write-Host "=== 2. Start core services ==="
docker compose up -d qdrant graph-rag-service rag-agent-service legal-ui

Write-Host "=== 3. Wait for Qdrant ==="
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:6333/readyz" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 2
}
if (-not $ready) { throw "Qdrant not ready on :6333" }

Write-Host "=== 4. Init collection (host) ==="
$env:QDRANT_URL = "http://localhost:6333"
pip install qdrant-client -q
python scripts/init_qdrant.py

Write-Host "=== 5. Ingest sample ($IngestLimit PDFs) ==="
docker compose --profile ingest run --rm ingestion --limit $IngestLimit

Write-Host "=== 6. Link amendment graph edges (optional) ==="
python scripts/link_amendments.py

Write-Host "=== 7. Health checks ==="
Invoke-RestMethod http://localhost:8080/health
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8500/health

Write-Host "=== 8. Test query ==="
$body = @{
    question = "What gazette notifications relate to Pakistan law after 2015?"
    filters  = @{ year_gte = 2015; jurisdiction = "PK" }
} | ConvertTo-Json -Depth 4

Invoke-RestMethod -Method Post -Uri "http://localhost:8000/query" `
    -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 6

Write-Host "Bootstrap complete."
