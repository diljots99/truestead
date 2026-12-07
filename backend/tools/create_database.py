"""Create another empty database on the local PostgreSQL, and print its DATABASE_URL.

    uv run python tools/create_database.py truestead_real

Reads DATABASE_URL from backend/.env to find the server. Nothing is changed in .env; set
DATABASE_URL yourself (see docs/local-development.md, "Your own data").
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
from psycopg import sql


def main() -> None:
    if len(sys.argv) != 2 or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", sys.argv[1]):
        sys.exit("Usage: create_database.py <name>   (lowercase letters, digits and underscores)")
    name = sys.argv[1]
    env = Path(__file__).resolve().parent.parent / ".env"
    match = re.search(r"^DATABASE_URL=(\S+)", env.read_text(encoding="utf-8"), re.MULTILINE)
    if not match:
        sys.exit("DATABASE_URL is not set in backend/.env.")
    parsed = urlparse(match.group(1))
    admin_url = urlunparse(parsed._replace(path="/postgres"))
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone()
        if exists:
            print(f"The database {name} already exists.")
        else:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            print(f"Created the database {name}.")
    print(f"DATABASE_URL={urlunparse(parsed._replace(path='/' + name))}")


if __name__ == "__main__":
    main()
