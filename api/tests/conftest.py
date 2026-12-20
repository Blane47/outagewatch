"""Tests run against a real Postgres and Redis (Compose locally, service containers in CI).

They use their own database (outagewatch_api_test) and Redis db 15, so they never touch
the data in a running dev stack.
"""

import os
from dataclasses import replace

import psycopg
import pytest
import redis
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row

from app.config import load
from app.main import create_app
from app.migrate import migrate

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://outagewatch:outagewatch@localhost:55432/outagewatch_api_test"
)
TEST_REDIS = os.environ.get("TEST_REDIS_URL", "redis://localhost:56379/15")


def ensure_database(url: str) -> None:
    name = psycopg.conninfo.conninfo_to_dict(url)["dbname"]
    admin_url = psycopg.conninfo.make_conninfo(url, dbname="postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture(scope="session")
def settings():
    ensure_database(TEST_DB)
    migrate(TEST_DB)
    return replace(
        load(),
        database_url=TEST_DB,
        redis_url=TEST_REDIS,
        areas=("Molyko", "Muea", "Great Soppo"),
        admin_token="test-only-admin-token",
        reports_per_hour=5,
    )


@pytest.fixture(autouse=True)
def clean(settings):
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute("TRUNCATE restorations, reports, incidents RESTART IDENTITY CASCADE")
    redis.Redis.from_url(settings.redis_url).flushdb()


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def db(settings):
    with psycopg.connect(settings.database_url, autocommit=True, row_factory=dict_row) as conn:
        yield conn


@pytest.fixture
def queue(settings):
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


def make_incident(db, area="Molyko", utility="power", status="confirmed", reports=3):
    return db.execute(
        "INSERT INTO incidents (area, utility, status, started_at, last_report_at, report_count)"
        " VALUES (%s, %s, %s, now() - interval '40 minutes', now(), %s) RETURNING id",
        (area, utility, status, reports),
    ).fetchone()["id"]
