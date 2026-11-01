$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
  Write-Host 'Created .env; edit it to set OPENAI_API_KEY if you need live AI messages.'
}
docker compose version
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose is not available.' }
docker compose build
if ($LASTEXITCODE -ne 0) { throw 'Docker image build failed.' }
docker compose up -d mongo
if ($LASTEXITCODE -ne 0) { throw 'MongoDB failed to start.' }
docker compose --profile setup run --rm seed
if ($LASTEXITCODE -ne 0) { throw 'Database initialization check failed.' }
docker compose run --rm --no-deps frontend npm ci
if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
docker compose up -d backend frontend
if ($LASTEXITCODE -ne 0) { throw 'Application failed to start.' }
Write-Host 'Frontend: http://localhost:5173 | API: http://localhost:8000/docs'
