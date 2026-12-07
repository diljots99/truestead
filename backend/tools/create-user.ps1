# Creates a household owner (and Django superuser) with a generated password.
# Usage (from the repository root):  create-user.cmd you@example.com [database] ["Your name"]
# The password is written to .env.local-users at the repository root, never printed.
param(
  [Parameter(Mandatory = $true)][string]$Email,
  [string]$Database = "truestead_real",
  [string]$Name = "Me"
)
$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $backend ".env"
$url = ((Get-Content $envFile) | Where-Object { $_ -match '^DATABASE_URL=' } | Select-Object -Last 1) -replace '^DATABASE_URL=', ''
$u = [Uri]$url
$env:DATABASE_URL = $u.GetLeftPart([UriPartial]::Authority) + "/$Database"
Set-Location $backend
uv run python manage.py create_household --email $Email --name $Name --admin
