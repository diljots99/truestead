# Starts the whole local stack: database, migrations, backend (8000) and frontend (3000).
# Usage (from the repository root):  dev.cmd [database]     default database: truestead_real
# Each service opens in its own window; close a window to stop that service.
param([string]$Database = "truestead_real")

$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $backend
$envFile = Join-Path $backend ".env"
if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $root ".env.example") $envFile }
if (-not (Test-Path (Join-Path $root "frontend\.env.local"))) {
  Copy-Item (Join-Path $root "frontend\.env.example") (Join-Path $root "frontend\.env.local")
}

function Get-DbUrl { ((Get-Content $envFile) | Where-Object { $_ -match '^DATABASE_URL=' } | Select-Object -Last 1) -replace '^DATABASE_URL=', '' }

Write-Host "Starting PostgreSQL..."
$stamp = (Get-Item $envFile).LastWriteTimeUtc
Start-Process powershell -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $PSScriptRoot "start-db.ps1") -WindowStyle Normal
$deadline = (Get-Date).AddMinutes(3)
while ($true) {
  if ((Get-Item $envFile).LastWriteTimeUtc -gt $stamp) {
    $uri = [Uri](Get-DbUrl)
    if ((Test-NetConnection -ComputerName 127.0.0.1 -Port $uri.Port -WarningAction SilentlyContinue).TcpTestSucceeded) { break }
  }
  if ((Get-Date) -gt $deadline) { throw "PostgreSQL did not start within 3 minutes." }
  Start-Sleep -Seconds 2
}

Set-Location $backend
uv sync --quiet
uv run python tools/create_database.py $Database | Select-Object -First 1
$u = [Uri](Get-DbUrl)
$env:DATABASE_URL = $u.GetLeftPart([UriPartial]::Authority) + "/$Database"
Write-Host "Using database $Database"
uv run python manage.py migrate --noinput
uv run python manage.py db_grants

# The web server shares pooled database connections; opening one per request is slow on Windows.
# $env:DB_POOL = "0" before running this turns it off.
if (-not $env:DB_POOL) { $env:DB_POOL = "1" }
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$backend'; uv run python manage.py runserver 8000"
Set-Location (Join-Path $root "frontend")
if (-not (Test-Path "node_modules")) { pnpm install }
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$(Get-Location)'; pnpm dev"
Write-Host ""
Write-Host "Open http://localhost:3000   (API http://localhost:8000, admin http://localhost:3000/admin/)"
Write-Host "Create your first user with:  create-user.cmd you@example.com $Database"
