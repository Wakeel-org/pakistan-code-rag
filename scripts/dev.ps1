# Live-reload dev stack — edit code/templates/CSS without docker build
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "Starting LAW stack with live reload (docker-compose.dev.yml)" -ForegroundColor Cyan
Write-Host "Edit legal-ui/, rag-agent/, graph-rag-service/ — save file, refresh browser." -ForegroundColor Yellow
Write-Host ""

docker compose -f docker-compose.yml -f docker-compose.dev.yml up
