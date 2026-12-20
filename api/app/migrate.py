"""Apply SQL migrations in order, once each.

Runs as a Kubernetes initContainer before every API pod starts (and as the `migrate`
service in Compose). Several pods may start at once, so a Postgres advisory lock makes
sure only one of them applies migrations; the others wait, then find nothing to do.

Migrations must be expand/contract: a new file may only ADD (columns, tables, indexes)
while old pods are still serving. Removing something old is a later, separate migration.
"""

import logging
import os
import sys
import time
from pathlib import Path

import psycopg

LOCK_ID = 4370001  # any constant; shared by every pod running migrations
MIGRATIONS_DIR = Path(os.environ.get("MIGRATIONS_DIR", Path(__file__).parent.parent / "migrations"))

log = logging.getLogger("outagewatch.migrate")


def connect_with_retry(conninfo: str, attempts: int = 30, delay: float = 2.0) -> psycopg.Connection:
    for attempt in range(1, attempts + 1):
        try:
            return psycopg.connect(conninfo, autocommit=True, connect_timeout=5)
        except psycopg.OperationalError:
            if attempt == attempts:
                raise
            log.warning("database not reachable yet (attempt %d/%d)", attempt, attempts)
            time.sleep(delay)
    raise RuntimeError("unreachable")


def migrate(conninfo: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
    applied: list[str] = []
    with connect_with_retry(conninfo) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " version text PRIMARY KEY,"
                " applied_at timestamptz NOT NULL DEFAULT now())"
            )
            done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
            for path in sorted(directory.glob("*.sql")):
                if path.stem in done:
                    continue
                with conn.transaction():
                    conn.execute(path.read_text(encoding="utf-8"))
                    conn.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,)
                    )
                applied.append(path.stem)
                log.info("applied migration %s", path.stem)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
    return applied


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from app.config import load

    result = migrate(load().database_url)
    print(f"migrations applied: {result or 'none (already up to date)'}")
    sys.exit(0)
