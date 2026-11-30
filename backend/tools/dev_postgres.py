"""Start a local PostgreSQL for development and tests without Docker.

Run with:
    uv run --no-project --python 3.12 --with pgserver --with tzdata python tools/dev_postgres.py

Prints a DATABASE_URL and keeps the server running until interrupted. Data lives in
backend/.pgdata (git-ignored). CI uses PostgreSQL 17 through Testcontainers instead.

The Windows build of pgserver ships without PostgreSQL's time-zone database, so even "UTC" is
rejected. On first run this copies the compiled zone files from the `tzdata` package (the same
TZif format PostgreSQL reads) into the server's share/timezone directory.
"""

import pathlib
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


ensure_timezone_data()
data_dir = pathlib.Path(__file__).resolve().parent.parent / ".pgdata"
server = pgserver.get_server(data_dir, cleanup_mode="stop")
print("DATABASE_URL=" + server.get_uri(), flush=True)
print(server.psql("select version(), now() at time zone 'Asia/Kolkata';"), flush=True)
try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    pass
