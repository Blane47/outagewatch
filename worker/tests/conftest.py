"""Worker tests use their own database and Redis db 14.

The schema comes from api/migrations: the API owns the schema, the worker only uses it.
"""

import os
from pathlib import Path

import psycopg
import pytest
import redis
from psycopg import sql
from psycopg.rows import dict_row

MIGRATIONS = Path(
    os.environ.get("MIGRATIONS_DIR", Path(__file__).resolve().parents[2] / "api" / "migrations")
)
TEST_DB = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://outagewatch:outagewatch@localhost:55432/outagewatch_worker_test",
)
TEST_REDIS = os.environ.get("TEST_REDIS_URL", "redis://localhost:56379/14")


@pytest.fixture(scope="session")
def database_url():
    name = psycopg.conninfo.conninfo_to_dict(TEST_DB)["dbname"]
    admin_url = psycopg.conninfo.make_conninfo(TEST_DB, dbname="postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    with psycopg.connect(TEST_DB, autocommit=True) as conn:
        for path in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
    return TEST_DB


@pytest.fixture
def db(database_url):
    with psycopg.connect(database_url, autocommit=True, row_factory=dict_row) as conn:
        conn.execute("TRUNCATE restorations, reports, incidents RESTART IDENTITY CASCADE")
        yield conn


@pytest.fixture
def queue():
    r = redis.Redis.from_url(TEST_REDIS, decode_responses=True)
    r.flushdb()
    return r


def add_report(db, area="Molyko", utility="power", minutes_ago=0, hidden=False):
    return db.execute(
        "INSERT INTO reports (area, utility, device, created_at, hidden)"
        " VALUES (%s, %s, 'test', now() - make_interval(mins => %s), %s) RETURNING id",
        (area, utility, minutes_ago, hidden),
    ).fetchone()["id"]


def incidents(db):
    return db.execute(
        "SELECT id, area, utility, status, report_count, close_reason FROM incidents ORDER BY id"
    ).fetchall()
