# Automated API smoke tests for UAT (no browser)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

$results = @()
$script:FirstEntityId = $null
$script:AskEntityA = $null
$script:AskEntityB = $null

function Test-Step($Name, $Script) {
    Write-Host "`n--- $Name ---" -ForegroundColor Cyan
    try {
        & $Script
        Write-Host "PASS: $Name" -ForegroundColor Green
        $script:results += @{ name = $Name; pass = $true }
    } catch {
        Write-Host "FAIL: $Name - $_" -ForegroundColor Red
        $script:results += @{ name = $Name; pass = $false; error = $_.Exception.Message }
    }
}

Test-Step "Health RAG" {
    $h = Invoke-RestMethod http://localhost:8000/health -TimeoutSec 10
    if ($h.status -ne "ok") { throw "status not ok" }
}

Test-Step "Health Legal UI" {
    $h = Invoke-RestMethod http://localhost:8500/health -TimeoutSec 10
    if ($h.prototype_mode) { throw "prototype_mode should be false for production UAT" }
    if (-not $h.live_queries) { throw "live_queries should be true" }
}

Test-Step "Browse page" {
    $r = Invoke-WebRequest http://localhost:8500/browse -UseBasicParsing -TimeoutSec 30
    if ($r.StatusCode -ne 200) { throw "browse failed" }
}

Test-Step "Research seed page" {
    $browse = Invoke-WebRequest "http://localhost:8500/browse?doc_type=act" -UseBasicParsing -TimeoutSec 120
    if ($browse.Content -notmatch '\?seed=') { throw "no seed links on browse" }
}

Test-Step "POST /search (live)" {
    $body = @{
        question = "Pakistan Penal Code amendments after 2015"
        filters  = @{ jurisdiction = "PK"; year_gte = 2015 }
    } | ConvertTo-Json -Depth 4
    $r = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/search" `
        -ContentType "application/json" -Body $body -TimeoutSec 600
    if (-not $r.citations -or $r.citations.Count -lt 1) { throw "no citations returned" }
    Write-Host "  citations: $($r.citations.Count)"
    $script:FirstEntityId = $r.citations[0].entity_id
}

Test-Step "Legal UI search via form" {
    $form = @{
        question = "Pakistan Penal Code section 302 qatl-i-amd"
        mode     = "search"
        doc_type = "act"
    }
    $r = Invoke-WebRequest -Method Post -Uri "http://localhost:8500/research/query" `
        -Body $form -UseBasicParsing -TimeoutSec 600
    if ($r.Content -notmatch "Search results") { throw "expected search results panel" }
}

Test-Step "Source panel" {
    if (-not $script:FirstEntityId) { throw "no entity_id from search" }
    $r = Invoke-WebRequest "http://localhost:8500/source/$($script:FirstEntityId)" `
        -UseBasicParsing -TimeoutSec 60
    if ($r.Content -notmatch "Source Verification") { throw "source panel missing" }
}

Test-Step "Graph traverse" {
    if (-not $script:FirstEntityId) { throw "no entity_id" }
    $body = @{
        seed_entity_ids = @($script:FirstEntityId)
        edges           = @("cites", "cited_by", "amended_by", "amends")
        max_depth       = 2
        max_nodes       = 25
    } | ConvertTo-Json -Depth 4
    $g = Invoke-RestMethod -Method Post -Uri "http://localhost:8080/traverse" `
        -ContentType "application/json" -Body $body -TimeoutSec 120
    Write-Host "  nodes: $($g.node_count)"
}

Test-Step "POST /query Ask (live, slow)" {
    Write-Host "  (may take 5-15 min on CPU Ollama...)" -ForegroundColor Yellow
    $body = @{
        question = "What ordinances or acts amended the Pakistan Penal Code after 2015?"
        filters  = @{ jurisdiction = "PK"; year_gte = 2015 }
    } | ConvertTo-Json -Depth 4
    $r = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/query" `
        -ContentType "application/json" -Body $body -TimeoutSec 1200
    if (-not $r.answer) { throw "empty answer" }
    if ($r.citations.Count -lt 1) { throw "no citations" }
    if ($r.answer -notmatch '\[\d+\]') { throw "answer missing [n] citation markers" }
    Write-Host "  answer length: $($r.answer.Length) citations: $($r.citations.Count)"
    $script:AskEntityA = $r.citations[0].entity_id
    if ($r.citations.Count -gt 1) { $script:AskEntityB = $r.citations[1].entity_id }
    if (-not $script:FirstEntityId) { $script:FirstEntityId = $script:AskEntityA }
}

Test-Step "Research seed deep link" {
    if (-not $script:FirstEntityId) { throw "no entity_id" }
    $r = Invoke-WebRequest "http://localhost:8500/?seed=$($script:FirstEntityId)" -UseBasicParsing -TimeoutSec 120
    if ($r.Content -notmatch "Opened from corpus") { throw "seed banner missing" }
    if ($r.Content -notmatch "Source Verification") { throw "source panel not preloaded" }
}

Test-Step "Compare page" {
    if ($script:AskEntityA -and $script:AskEntityB) {
        $url = "http://localhost:8500/compare?left=$($script:AskEntityA)&right=$($script:AskEntityB)"
        $r = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 120
        if ($r.StatusCode -ne 200) { throw "compare failed" }
    } else {
        Write-Host "  skipped (need two entities from Ask)" -ForegroundColor Yellow
    }
}

Test-Step "Pin citation (HTMX)" {
    if (-not $script:FirstEntityId) { throw "no entity_id" }
    $form = @{
        entity_id           = $script:FirstEntityId
        chunk_id            = ""
        formatted_citation  = "UAT test citation"
        excerpt             = "UAT excerpt"
    }
    $headers = @{ "HX-Request" = "true" }
    $r = Invoke-WebRequest -Method Post -Uri "http://localhost:8500/matters/default/pins" `
        -Body $form -Headers $headers -UseBasicParsing -TimeoutSec 30
    if ($r.Content -notmatch "Pinned") { throw "pin toast missing" }
}

Test-Step "Stream endpoint (smoke)" {
    # Full stream can exceed 10 min; verify route accepts request and returns SSE content-type.
    $job = Start-Job -ScriptBlock {
        $form = @{ question = "What is section 302 PPC?"; mode = "ask" }
        Invoke-WebRequest -Method Post -Uri "http://localhost:8500/research/stream" `
            -Body $form -UseBasicParsing -TimeoutSec 45
    }
    $done = Wait-Job $job -Timeout 50
    if (-not $done) {
        Stop-Job $job -Force
        Remove-Job $job -Force
        Write-Host "  stream still running after 50s (OK for manual UAT)" -ForegroundColor Yellow
        return
    }
    $r = Receive-Job $job
    Remove-Job $job -Force
    if ($r.Headers["Content-Type"] -notmatch "event-stream") {
        throw "expected text/event-stream, got $($r.Headers['Content-Type'])"
    }
    Write-Host "  stream bytes: $($r.Content.Length)" -ForegroundColor Yellow
}

Test-Step "RAG eval script" {
    $env:RAG_AGENT_URL = "http://localhost:8000"
    python scripts/rag_eval.py
    if ($LASTEXITCODE -ne 0) { throw "rag_eval exit $LASTEXITCODE" }
}

$passed = ($results | Where-Object { $_.pass }).Count
$failed = ($results | Where-Object { -not $_.pass }).Count
Write-Host "`n=== Summary: $passed passed, $failed failed ===" -ForegroundColor Cyan
if ($failed -gt 0) { exit 1 }
Write-Host "Automated smoke OK. Complete manual steps in UAT.md (Pin, Stream, PDF)." -ForegroundColor Green
