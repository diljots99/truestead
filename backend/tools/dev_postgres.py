"""Start a local PostgreSQL for development and tests without Docker.

Run with (from the backend/ folder):
    uv run --no-project --python 3.12 --with pgserver --with tzdata python tools/dev_postgres.py

or use the wrapper `tools/start-db.ps1`. The server runs until you press Ctrl+C. Data lives in
backend/.pgdata (git-ignored). CI uses PostgreSQL 17 through Testcontainers instead.

On start it creates the `truestead` database if needed and writes DATABASE_URL and
TEST_DATABASE_URL into backend/.env (created from ../.env.example if missing), because the port is
chosen fresh each time. Nothing else in .env is touched.

The Windows build of pgserver ships without PostgreSQL's time-zone database, so even "UTC" is
rejected. On first run this copies the compiled zone files from the `tzdata` package (the same
TZif format PostgreSQL reads) into the server's share/timezone directory.
"""

import pathlib
import re
import shutil
import subprocess
import time

import pgserver  # type: ignore[import-not-found]
import tzdata  # type: ignore[import-not-found]


def ensure_timezone_data() -> None:
    pg_config = pathlib.Path(pgserver.__file__).parent / "pginstall" / "bin" / "pg_config"
    share = subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
        [str(pg_config), "--sharedir"], capture_output=True, text=True, check=True
    ).stdout.strip()
    target = pathlib.Path(share) / "timezone"
    if (target / "UTC").exists():
        return
    source = pathlib.Path(tzdata.__file__).parent / "zoneinfo"
    shutil.copytree(
        source,
        target,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__init__.py", "__pycache__", "*.pyc"),
    )
    print(f"Installed time-zone data into {target}", flush=True)




def set_env_values(path: pathlib.Path, values: dict[str, str]) -> None:
    """Set KEY=value lines in a .env file: replace every existing line for the key with one."""
    if not path.exists():
        template = path.parent.parent / ".env.example"
        path.write_text(template.read_text(encoding="utf-8") if template.exists() else "")
    lines = path.read_text(encoding="utf-8").splitlines()
    for key, value in values.items():
        pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
        kept = [ln for ln in lines if not pattern.match(ln)]
        index = next((i for i, ln in enumerate(lines) if pattern.match(ln)), len(kept))
        kept.insert(min(index, len(kept)), f"{key}={value}")
        lines = kept
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


ensure_timezone_data()
root = pathlib.Path(__file__).resolve().parent.parent
server = pgserver.get_server(root / ".pgdata", cleanup_mode="stop")
if "truestead" not in server.psql("select datname from pg_database;"):
    server.psql("create database truestead;")
url = re.sub(r"/[^/]*$", "/truestead", server.get_uri())
set_env_values(root / ".env", {"DATABASE_URL": url, "TEST_DATABASE_URL": url})
print("PostgreSQL is running. backend/.env now has:", flush=True)
print("  DATABASE_URL=" + url, flush=True)
print("Leave this window open. Press Ctrl+C to stop the database.", flush=True)
try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    pass
