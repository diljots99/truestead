# Start the local PostgreSQL (no Docker). Run from anywhere; leave the window open.
Set-Location (Join-Path $PSScriptRoot "..")
uv run --no-project --python 3.12 --with pgserver --with tzdata python tools/dev_postgres.py
