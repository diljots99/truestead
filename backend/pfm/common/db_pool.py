"""Clean-up for pooled database connections (on when `DB_POOL=1`).

A pooled connection is handed to another request, possibly for another household, so whatever a
request set on the session is cleared before the pool offers it again. The application sets two
things: `app.tenant_id`, which every row-level security policy reads, and, in a few places, the
role. A connection that cannot be cleared raises here, and the pool then throws it away.
"""

from __future__ import annotations

from typing import Any


def reset_session(conn: Any) -> None:
    conn.execute("RESET ROLE")
    conn.execute("SELECT set_config('app.tenant_id', '', false)")
    conn.commit()
