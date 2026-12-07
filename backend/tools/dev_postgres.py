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

from __future__ import annotations

import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
from types import FrameType

import pgserver
import tzdata

_STARTUP_TIMEOUT_SECONDS = 120
_STOP_TIMEOUT_SECONDS = 60


def pg_bin(name: str) -> pathlib.Path:
    suffix = ".exe" if os.name == "nt" else ""
    return pathlib.Path(pgserver.__file__).parent / "pginstall" / "bin" / f"{name}{suffix}"


def ensure_timezone_data() -> None:
    share = subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
        [str(pg_bin("pg_config")), "--sharedir"], capture_output=True, text=True, check=True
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


def _find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _read_running_endpoint(pgdata: pathlib.Path) -> tuple[str, int] | None:
    status = subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
        [str(pg_bin("pg_ctl")), "-D", str(pgdata), "status"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if status.returncode != 0:
        return None
    pid_file = pgdata / "postmaster.pid"
    if not pid_file.exists():
        return None
    lines = pid_file.read_text(encoding="utf-8").splitlines()
    if len(lines) < 6:
        return None
    port = int(lines[3].strip())
    host = lines[5].strip() or "127.0.0.1"
    return host, port


def _ensure_initialized(pgdata: pathlib.Path) -> None:
    if (pgdata / "PG_VERSION").exists():
        return
    pgdata.mkdir(parents=True, exist_ok=True)
    subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
        [
            str(pg_bin("initdb")),
            "-D",
            str(pgdata),
            "--auth=trust",
            "--auth-local=trust",
            "--encoding=utf8",
            "-U",
            "postgres",
        ],
        stdin=subprocess.DEVNULL,
        check=True,
    )


def _start_server(pgdata: pathlib.Path, log_file: pathlib.Path) -> tuple[str, int]:
    host = "127.0.0.1"
    port = _find_free_port(host)
    # Keep the log file outside PGDATA: during crash recovery on Windows, Postgres fsyncs every
    # file inside PGDATA and hits a ~30s sharing violation if it also holds PGDATA/log open.
    # Detach Postgres from the console group so Ctrl+C stops this script cleanly via pg_ctl stop
    # instead of terminating Postgres mid-flight with STATUS_CONTROL_C_EXIT (0xC000013A).
    creationflags = (
        subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        if os.name == "nt"
        else 0
    )
    start_new_session = os.name != "nt"

    cmd = [
        str(pg_bin("pg_ctl")),
        "-D",
        str(pgdata),
        "-w",
        "-t",
        str(_STARTUP_TIMEOUT_SECONDS),
        "-o",
        f"-h {host}",
        "-o",
        f"-p {port}",
        "-l",
        str(log_file),
        "start",
    ]

    # Use temp files rather than PIPE: pg_ctl spawns postgres.exe, which can hold pipe descriptors
    # open and cause subprocess.run(..., capture_output=True) to hang until timeout.
    with (
        tempfile.TemporaryFile("w+", encoding="utf-8") as stdout_f,
        tempfile.TemporaryFile("w+", encoding="utf-8") as stderr_f,
    ):
        try:
            subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=stdout_f,
                stderr=stderr_f,
                text=True,
                check=True,
                timeout=_STARTUP_TIMEOUT_SECONDS + 10,
                creationflags=creationflags,
                start_new_session=start_new_session,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            stdout_f.seek(0)
            stderr_f.seek(0)
            ctl_out = (stdout_f.read() + "\n" + stderr_f.read()).strip()
            if ctl_out:
                print(ctl_out, flush=True)
            if log_file.exists():
                tail = "\n".join(log_file.read_text(encoding="utf-8").splitlines()[-30:])
                print(f"--- Last lines of {log_file} ---\n{tail}", flush=True)
            raise SystemExit(1) from exc

    return host, port


def _stop_server(pgdata: pathlib.Path) -> None:
    result = subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
        [
            str(pg_bin("pg_ctl")),
            "-D",
            str(pgdata),
            "-w",
            "-t",
            str(_STOP_TIMEOUT_SECONDS),
            "-m",
            "fast",
            "stop",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        timeout=_STOP_TIMEOUT_SECONDS + 5,
    )
    if result.returncode == 0:
        print("PostgreSQL stopped cleanly.", flush=True)


def _ensure_database(admin_uri: str, name: str) -> None:
    dbs = subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
        [str(pg_bin("psql")), admin_uri, "-Atqc", "SELECT datname FROM pg_database;"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.splitlines()
    if name not in dbs:
        subprocess.run(  # noqa: S603 (fixed arguments, bundled binary)
            [
                str(pg_bin("psql")),
                admin_uri,
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f"CREATE DATABASE {name};",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )


def main() -> None:
    stop_event = threading.Event()

    def _request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, _request_stop)
    sigbreak = getattr(signal, "SIGBREAK", None)
    if sigbreak is not None:
        signal.signal(sigbreak, _request_stop)
    ensure_timezone_data()
    root = pathlib.Path(__file__).resolve().parent.parent
    pgdata = root / ".pgdata"
    log_file = root / ".pgdata.log"

    _ensure_initialized(pgdata)
    (pgdata / ".handle_pids.json").unlink(missing_ok=True)

    existing = _read_running_endpoint(pgdata)
    started_here = existing is None
    if existing is not None:
        host, port = existing
    else:
        host, port = _start_server(pgdata, log_file)

    try:
        admin_uri = f"postgresql://postgres:@{host}:{port}/postgres"
        _ensure_database(admin_uri, "truestead")
        url = f"postgresql://postgres:@{host}:{port}/truestead"
        set_env_values(root / ".env", {"DATABASE_URL": url, "TEST_DATABASE_URL": url})
        print("PostgreSQL is running. backend/.env now has:", flush=True)
        print("  DATABASE_URL=" + url, flush=True)
        if started_here:
            print("Leave this window open. Press Ctrl+C to stop the database.", flush=True)
        else:
            print("Connected to already-running PostgreSQL.", flush=True)
        while not stop_event.is_set():
            stop_event.wait(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        if started_here:
            _stop_server(pgdata)


if __name__ == "__main__":
    main()
