$ErrorActionPreference = 'Stop'
Write-Host '=== NICHE Dev2 precheck ===' -ForegroundColor Cyan
python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Python tests failed.' }
python -m compileall -q agent services tests app.py frontend_bridge.py
if ($LASTEXITCODE -ne 0) { throw 'Python compileall failed.' }
if (-not $env:NICHE_API_TOKEN) { Write-Host 'HTTP smoke skipped: set NICHE_API_TOKEN after Backend is running.' -ForegroundColor Yellow }
else {
  if (-not $env:NICHE_API_BASE_URL) { $env:NICHE_API_BASE_URL = 'http://127.0.0.1:8000' }
  python scripts/smoke_live_api.py --merchant MCH-018 --cross-merchant MCH-011
  if ($LASTEXITCODE -ne 0) { throw 'Live HTTP smoke failed or was blocked.' }
}
Write-Host 'Precheck complete. Browser smoke and Joint UAT remain separate acceptance steps.' -ForegroundColor Green
