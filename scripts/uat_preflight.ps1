# Pre-flight for production UAT — Pakistan Code RAG
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "=== Qdrant collection ===" -ForegroundColor Cyan
$col = curl.exe -s http://localhost:6333/collections/pk_legal | ConvertFrom-Json
Write-Host "Collection: pk_legal"
Write-Host "Points: $($col.result.points_count)"

Write-Host "`n=== Ollama models (host) ===" -ForegroundColor Cyan
ollama list

Write-Host "`n=== Docker stack ===" -ForegroundColor Cyan
docker compose up -d qdrant graph-rag-service rag-agent-service legal-ui

Write-Host "`n=== Health checks ===" -ForegroundColor Cyan
@(
    @{ Name = "Qdrant"; Url = "http://localhost:6333/readyz" },
    @{ Name = "RAG Agent"; Url = "http://localhost:8000/health" },
    @{ Name = "Graph RAG"; Url = "http://localhost:8080/health" },
    @{ Name = "Legal UI"; Url = "http://localhost:8500/health" }
) | ForEach-Object {
    try {
        $r = Invoke-RestMethod -Uri $_.Url -TimeoutSec 10
        Write-Host "  $($_.Name): OK" -ForegroundColor Green
        if ($_.Name -eq "Legal UI") {
            Write-Host "    prototype_mode=$($r.prototype_mode) live_queries=$($r.live_queries)"
        }
    } catch {
        Write-Host "  $($_.Name): FAIL - $_" -ForegroundColor Red
        exit 1
    }
}

Write-Host "`n=== Amendment graph (optional, may take several minutes) ===" -ForegroundColor Cyan
$runLink = $env:UAT_RUN_LINK_AMENDMENTS -eq "1"
if (-not $runLink) {
    $answer = Read-Host "Run link_amendments.py now? [y/N]"
    $runLink = ($answer -eq "y")
}
if ($runLink) {
    $env:QDRANT_URL = "http://localhost:6333"
    python scripts/link_amendments.py
}

Write-Host "`nPre-flight complete. Open http://localhost:8500 and follow UAT.md" -ForegroundColor Green
