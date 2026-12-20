"""The worker loop end to end: real Redis queue in, grouped incident out."""

import os
import time
from dataclasses import replace

from conftest import TEST_REDIS, add_report, incidents
from worker import healthcheck
from worker.main import QUEUE_DEPTH, Config, Worker


def make_worker(database_url, tmp_path, **overrides):
    config = Config(
        database_url=database_url,
        redis_url=TEST_REDIS,
        poll_seconds=1,
        heartbeat_file=tmp_path / "beat",
    )
    return Worker(replace(config, **overrides))


def test_queued_reports_become_a_confirmed_incident(db, queue, database_url, tmp_path):
    worker = make_worker(database_url, tmp_path)
    for _ in range(3):
        queue.lpush(worker.config.queue_key, add_report(db))
    for _ in range(3):
        worker.run_once()
    assert incidents(db)[0]["status"] == "confirmed"
    assert queue.llen(worker.config.queue_key) == 0


def test_maintenance_recovers_a_report_lost_from_the_queue(db, queue, database_url, tmp_path):
    worker = make_worker(database_url, tmp_path)
    add_report(db, minutes_ago=5)  # saved, but its queue message never arrived
    worker.run_once()  # empty queue; first loop runs maintenance
    assert incidents(db)[0]["report_count"] == 1
    assert QUEUE_DEPTH._value.get() == 0


def test_loop_survives_redis_being_down(db, database_url, tmp_path):
    worker = make_worker(database_url, tmp_path, redis_url="redis://127.0.0.1:1/0")
    add_report(db, minutes_ago=5)
    worker.run_once()  # must not raise
    assert incidents(db)[0]["report_count"] == 1  # the sweep still works without Redis


def test_heartbeat_and_healthcheck(db, queue, database_url, tmp_path, monkeypatch):
    worker = make_worker(database_url, tmp_path)
    monkeypatch.setenv("HEARTBEAT_FILE", str(worker.config.heartbeat_file))
    assert healthcheck.main() == 1  # no heartbeat yet
    worker.run_once()
    assert healthcheck.main() == 0
    old = time.time() - 600
    os.utime(worker.config.heartbeat_file, (old, old))
    assert healthcheck.main() == 1


def test_stop_ends_the_loop(db, queue, database_url, tmp_path):
    worker = make_worker(database_url, tmp_path)
    worker.stop()
    worker.run()  # returns at once instead of looping forever


def test_loop_survives_postgres_being_down(queue, tmp_path):
    worker = make_worker("postgresql://nobody:nothing@127.0.0.1:1/none", tmp_path)
    queue.lpush(worker.config.queue_key, 42)
    worker.run_once()  # handle() and maintenance() both fail; neither may raise
    assert worker._conn is None
    assert worker.config.heartbeat_file.exists()  # the loop still turns


def test_config_reads_the_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example/db")
    monkeypatch.setenv("CONFIRM_THRESHOLD", "5")
    monkeypatch.setenv("MERGE_WINDOW_MINUTES", "60")
    config = Config.from_env()
    assert config.database_url == "postgresql://example/db"
    assert config.rules.confirm_threshold == 5
    assert config.rules.merge_window_minutes == 60
