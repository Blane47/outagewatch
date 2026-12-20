"""The worker loop: take report ids off the Redis queue, group them, tidy up on a timer.

One loop does three things:
  1. BRPOP a report id (waits up to POLL_SECONDS) and group it.
  2. Every MAINTENANCE_SECONDS: close stale incidents, sweep reports that never made it
     through the queue, refresh the gauges Prometheus scrapes.
  3. Touch the heartbeat file, which the liveness probe checks.

A Redis or Postgres outage never kills the loop: it logs, waits, and tries again. A report
popped from the queue but not saved as grouped (crash, DB blip) is not lost either: it is
still "unprocessed" in Postgres, so the next sweep finds it.
"""

import json
import logging
import os
import signal
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
import redis
from prometheus_client import Counter, Gauge, start_http_server
from psycopg.rows import dict_row

from worker.grouping import Rules, active_counts, close_stale, process_report, unprocessed_reports

log = logging.getLogger("outagewatch.worker")

PROCESSED = Counter(
    "outagewatch_worker_reports_processed_total", "Reports handled by the worker", ["outcome"]
)
CLOSED = Counter("outagewatch_incidents_closed_total", "Incidents closed by the worker", ["reason"])
ACTIVE = Gauge("outagewatch_incidents_active", "Open incidents", ["utility", "status"])
QUEUE_DEPTH = Gauge("outagewatch_queue_depth", "Report ids waiting in the Redis queue")
SWEPT = Counter("outagewatch_worker_swept_total", "Reports recovered by the sweep, not the queue")
ERRORS = Counter("outagewatch_worker_errors_total", "Worker loop errors", ["dependency"])
HEARTBEAT = Gauge(
    "outagewatch_worker_heartbeat_timestamp_seconds", "Last time the worker loop completed"
)


def event(name: str, **fields) -> None:
    log.info(json.dumps({"event": name, **fields}, default=str))


@dataclass(frozen=True)
class Config:
    database_url: str
    redis_url: str
    queue_key: str = "outagewatch:reports"
    poll_seconds: int = 5
    maintenance_seconds: int = 30
    metrics_port: int = 9100
    heartbeat_file: Path = Path("/tmp/worker-heartbeat")  # noqa: S108 (emptyDir in k8s)
    rules: Rules = field(default_factory=Rules)

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ.get
        return cls(
            database_url=env(
                "DATABASE_URL", "postgresql://outagewatch:outagewatch@localhost:55432/outagewatch"
            ),
            redis_url=env("REDIS_URL", "redis://localhost:56379/0"),
            poll_seconds=int(env("POLL_SECONDS", "5")),
            maintenance_seconds=int(env("MAINTENANCE_SECONDS", "30")),
            metrics_port=int(env("METRICS_PORT", "9100")),
            heartbeat_file=Path(env("HEARTBEAT_FILE", "/tmp/worker-heartbeat")),  # noqa: S108
            rules=Rules(
                merge_window_minutes=int(env("MERGE_WINDOW_MINUTES", "120")),
                confirm_threshold=int(env("CONFIRM_THRESHOLD", "3")),
                stale_hours=int(env("STALE_HOURS", "6")),
                sweep_after_seconds=int(env("SWEEP_AFTER_SECONDS", "30")),
            ),
        )


class Worker:
    def __init__(self, config: Config):
        self.config = config
        self.redis = redis.Redis.from_url(
            config.redis_url,
            socket_timeout=config.poll_seconds + 5,
            socket_connect_timeout=3,
            decode_responses=True,
        )
        self._conn: psycopg.Connection | None = None
        self._next_maintenance = 0.0
        self.stopping = False

    # -- connections -------------------------------------------------------------------
    def db(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(
                self.config.database_url, autocommit=True, row_factory=dict_row, connect_timeout=5
            )
        return self._conn

    def _drop_db(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    # -- the loop ----------------------------------------------------------------------
    def stop(self, *_args) -> None:
        event("stopping")
        self.stopping = True

    def run(self) -> None:
        event("started", queue=self.config.queue_key)
        while not self.stopping:
            self.run_once()
        self._drop_db()

    def run_once(self) -> None:
        report_id = self.next_report()
        if report_id is not None:
            self.handle(report_id)
        if time.monotonic() >= self._next_maintenance:
            self.maintenance()
            self._next_maintenance = time.monotonic() + self.config.maintenance_seconds
        self.beat()

    def next_report(self) -> int | None:
        try:
            item = self.redis.brpop([self.config.queue_key], timeout=self.config.poll_seconds)
        except redis.RedisError as exc:
            ERRORS.labels("redis").inc()
            event("redis_unavailable", error=type(exc).__name__)
            time.sleep(min(self.config.poll_seconds, 5))
            return None
        return int(item[1]) if item else None

    def handle(self, report_id: int) -> None:
        try:
            outcome = process_report(self.db(), report_id, self.config.rules)
        except psycopg.Error as exc:
            ERRORS.labels("postgres").inc()
            event("process_failed", report_id=report_id, error=type(exc).__name__)
            self._drop_db()
            return
        PROCESSED.labels(outcome).inc()
        event("report_processed", report_id=report_id, outcome=outcome)

    def maintenance(self) -> None:
        rules = self.config.rules
        try:
            conn = self.db()
            for reason in close_stale(conn, rules):
                CLOSED.labels(reason).inc()
            for report_id in unprocessed_reports(conn, rules):
                outcome = process_report(conn, report_id, rules)
                if outcome != "skipped":
                    SWEPT.inc()
                    PROCESSED.labels(outcome).inc()
            counts = active_counts(conn)
        except psycopg.Error as exc:
            ERRORS.labels("postgres").inc()
            event("maintenance_failed", error=type(exc).__name__)
            self._drop_db()
            return
        for utility in ("power", "water"):
            for status in ("pending", "confirmed"):
                ACTIVE.labels(utility, status).set(counts.get((utility, status), 0))
        try:
            QUEUE_DEPTH.set(self.redis.llen(self.config.queue_key))
        except redis.RedisError:
            ERRORS.labels("redis").inc()

    def beat(self) -> None:
        now = time.time()
        HEARTBEAT.set(now)
        try:
            self.config.heartbeat_file.write_text(str(int(now)))
        except OSError as exc:
            event("heartbeat_write_failed", error=str(exc))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config = Config.from_env()
    start_http_server(config.metrics_port)
    worker = Worker(config)
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    worker.run()


if __name__ == "__main__":
    main()
