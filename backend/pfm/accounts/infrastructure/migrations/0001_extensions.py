"""Accounts module start point: deliberately no PostgreSQL extension (research R6, T007).

The plan used `CREATE EXTENSION btree_gist` for a statement-overlap exclusion constraint. The
local no-Docker PostgreSQL (pgserver) does not ship that contrib extension, so a laptop could not
migrate. The same guarantee is given instead by a trigger on `statement` (migration 0005) that
takes a per-account advisory lock and refuses an overlapping, non-superseded period: two
simultaneous inserts for one account serialise, and exactly one succeeds. Docker, CI and
production behave identically.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies: list[tuple[str, str]] = []
    operations: list[migrations.operations.base.Operation] = []
