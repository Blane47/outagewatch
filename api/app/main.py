"""OutageWatch API: take outage reports, serve the live board, record "It's back" votes.

The API never groups reports itself. It saves each report, pushes its id onto a Redis
queue and returns 202 at once; the worker does the grouping. If Redis is down the report
is still saved, and the worker's sweep picks it up from Postgres later.
"""

import hashlib
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import redis
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from app import config
from app.config import UTILITIES, Settings

log = logging.getLogger("outagewatch.api")

RATE_WINDOW_SECONDS = 3600

REQUESTS = Counter(
    "outagewatch_http_requests_total", "HTTP requests handled", ["method", "route", "status"]
)
LATENCY = Histogram(
    "outagewatch_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 1.0, 2.5),
)
REPORTS = Counter("outagewatch_reports_created_total", "Outage reports saved", ["utility"])
RATE_LIMITED = Counter(
    "outagewatch_rate_limited_total", "Requests refused by the per-device limit", ["endpoint"]
)
ENQUEUE_FAILURES = Counter(
    "outagewatch_enqueue_failures_total", "Reports saved but not queued (worker sweep catches them)"
)
RESTORE_VOTES = Counter("outagewatch_restore_votes_total", "Counted 'It's back' votes")


def event(name: str, **fields) -> None:
    """One JSON log line per event, so logs can be searched by field."""
    log.info(json.dumps({"event": name, **fields}, default=str))


class ReportIn(BaseModel):
    area: str = Field(max_length=60)
    utility: Literal["power", "water"]
    note: str | None = Field(default=None, max_length=140)


def device_key(request: Request, device_id: str | None, salt: str) -> str:
    """A salted hash of the browser's random id (or, failing that, its IP).

    The raw id is never stored, so the database cannot be used to track a person.
    """
    raw = (device_id or "").strip()[:64]
    if not raw:
        raw = "ip:" + (request.client.host if request.client else "unknown")
    return hashlib.sha256(f"{salt}:{raw}".encode()).hexdigest()[:24]


def within_limit(r: redis.Redis, device: str, limit: int) -> tuple[bool, int]:
    """Fixed one-hour window per device. Fails open if Redis is down.

    Failing open is deliberate: a Redis outage should not stop people reporting. The
    edge limit at the ingress still applies, and the admin can hide spam afterwards.
    """
    now = time.time()
    key = f"outagewatch:rl:{device}:{int(now // RATE_WINDOW_SECONDS)}"
    retry_after = RATE_WINDOW_SECONDS - int(now % RATE_WINDOW_SECONDS)
    try:
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, RATE_WINDOW_SECONDS + 60)
        count, _ = pipe.execute()
    except redis.RedisError as exc:
        event("rate_limit_unavailable", error=type(exc).__name__)
        return True, 0
    return count <= limit, retry_after


def settings_of(request: Request) -> Settings:
    return request.app.state.settings


def pool_of(request: Request) -> ConnectionPool:
    return request.app.state.pool


def redis_of(request: Request) -> redis.Redis:
    return request.app.state.redis


def check_rate_limit(request: Request, device: str, endpoint: str) -> None:
    allowed, retry_after = within_limit(
        redis_of(request), device, settings_of(request).reports_per_hour
    )
    if not allowed:
        RATE_LIMITED.labels(endpoint).inc()
        raise HTTPException(
            status_code=429,
            detail="Too many reports from this device. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def require_admin(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    token = settings_of(request).admin_token
    if not token:
        raise HTTPException(status_code=404, detail="Not Found")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied.encode(), token.encode()):
        raise HTTPException(
            status_code=401, detail="Admin token required", headers={"WWW-Authenticate": "Bearer"}
        )


api = APIRouter(prefix="/api")
admin = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


@api.get("/areas")
def list_areas(request: Request):
    return {"areas": list(settings_of(request).areas), "utilities": list(UTILITIES)}


@api.post("/reports", status_code=202)
def create_report(
    body: ReportIn,
    request: Request,
    x_device_id: Annotated[str | None, Header()] = None,
):
    settings = settings_of(request)
    if body.area not in settings.areas:
        raise HTTPException(status_code=422, detail=f"Unknown area: {body.area}")
    device = device_key(request, x_device_id, settings.device_salt)
    check_rate_limit(request, device, "reports")

    note = (body.note or "").strip() or None
    with pool_of(request).connection() as conn:
        row = conn.execute(
            "INSERT INTO reports (area, utility, note, device) VALUES (%s, %s, %s, %s)"
            " RETURNING id",
            (body.area, body.utility, note, device),
        ).fetchone()
    REPORTS.labels(body.utility).inc()

    try:
        redis_of(request).lpush(settings.queue_key, row["id"])
    except redis.RedisError as exc:
        ENQUEUE_FAILURES.inc()
        event("enqueue_failed", report_id=row["id"], error=type(exc).__name__)

    event("report_created", report_id=row["id"], area=body.area, utility=body.utility)
    return {"id": row["id"], "status": "queued"}


@api.get("/incidents")
def list_incidents(
    request: Request,
    include_pending: bool = False,
    area: str | None = None,
    utility: Literal["power", "water"] | None = None,
):
    statuses = ["confirmed", "pending"] if include_pending else ["confirmed"]
    with pool_of(request).connection() as conn:
        rows = conn.execute(
            """
            SELECT i.id, i.area, i.utility, i.status, i.started_at, i.last_report_at,
                   i.report_count, i.restored_count,
                   floor(extract(epoch FROM now() - i.started_at) / 60)::int AS duration_minutes,
                   coalesce((
                       SELECT json_agg(n.note)
                       FROM (SELECT r.note FROM reports r
                             WHERE r.incident_id = i.id AND NOT r.hidden AND r.note IS NOT NULL
                             ORDER BY r.created_at DESC LIMIT 3) n
                   ), '[]'::json) AS notes
            FROM incidents i
            WHERE i.status = ANY(%(statuses)s)
              AND (%(area)s::text IS NULL OR i.area = %(area)s)
              AND (%(utility)s::text IS NULL OR i.utility = %(utility)s)
            ORDER BY i.started_at DESC
            """,
            {"statuses": statuses, "area": area, "utility": utility},
        ).fetchall()
        now = conn.execute("SELECT now() AS now").fetchone()["now"]
    return {"incidents": rows, "generated_at": now}


@api.post("/incidents/{incident_id}/restored")
def mark_restored(
    incident_id: int,
    request: Request,
    x_device_id: Annotated[str | None, Header()] = None,
):
    settings = settings_of(request)
    device = device_key(request, x_device_id, settings.device_salt)
    check_rate_limit(request, device, "restored")

    with pool_of(request).connection() as conn:
        incident = conn.execute(
            "SELECT id, status FROM incidents WHERE id = %s FOR UPDATE", (incident_id,)
        ).fetchone()
        if incident is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        if incident["status"] == "closed":
            raise HTTPException(status_code=409, detail="Incident is already closed")

        voted = conn.execute(
            "INSERT INTO restorations (incident_id, device) VALUES (%s, %s)"
            " ON CONFLICT DO NOTHING RETURNING incident_id",
            (incident_id, device),
        ).fetchone()
        if voted is None:
            row = conn.execute(
                "SELECT id, status, restored_count FROM incidents WHERE id = %s", (incident_id,)
            ).fetchone()
            return {**row, "counted": False}

        row = conn.execute(
            """
            UPDATE incidents SET
                restored_count = restored_count + 1,
                status       = CASE WHEN restored_count + 1 >= %(th)s THEN 'closed' ELSE status END,
                closed_at    = CASE WHEN restored_count + 1 >= %(th)s THEN now() ELSE closed_at END,
                close_reason = CASE WHEN restored_count + 1 >= %(th)s THEN 'restored'
                               ELSE close_reason END
            WHERE id = %(id)s
            RETURNING id, status, restored_count
            """,
            {"id": incident_id, "th": settings.restore_threshold},
        ).fetchone()
    RESTORE_VOTES.inc()
    event("restore_vote", incident_id=incident_id, status=row["status"])
    return {**row, "counted": True}


@admin.get("/reports")
def admin_list_reports(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    incident_id: int | None = None,
):
    with pool_of(request).connection() as conn:
        rows = conn.execute(
            """
            SELECT id, area, utility, note, device, created_at, incident_id, hidden
            FROM reports
            WHERE (%(incident)s::bigint IS NULL OR incident_id = %(incident)s)
            ORDER BY id DESC LIMIT %(limit)s
            """,
            {"incident": incident_id, "limit": limit},
        ).fetchall()
    return {"reports": rows}


@admin.post("/reports/{report_id}/hide")
def admin_hide_report(report_id: int, request: Request):
    """Hide a spam report and take it back out of its incident's count."""
    threshold = settings_of(request).confirm_threshold
    with pool_of(request).connection() as conn:
        hidden = conn.execute(
            "UPDATE reports SET hidden = true WHERE id = %s AND NOT hidden RETURNING incident_id",
            (report_id,),
        ).fetchone()
        if hidden is None:
            exists = conn.execute("SELECT 1 FROM reports WHERE id = %s", (report_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="Report not found")
            return {"id": report_id, "hidden": True, "changed": False}
        if hidden["incident_id"] is not None:
            conn.execute(
                """
                UPDATE incidents SET
                    report_count = greatest(report_count - 1, 0),
                    status = CASE WHEN status = 'confirmed' AND report_count - 1 < %(th)s
                                  THEN 'pending' ELSE status END
                WHERE id = %(id)s AND status <> 'closed'
                """,
                {"id": hidden["incident_id"], "th": threshold},
            )
    event("report_hidden", report_id=report_id, incident_id=hidden["incident_id"])
    return {"id": report_id, "hidden": True, "changed": True, "incident_id": hidden["incident_id"]}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or config.load()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # open(wait=False): the API starts even if Postgres is not up yet; /readyz
        # stays 503 until it is, so Kubernetes sends it no traffic meanwhile.
        pool = ConnectionPool(
            settings.database_url,
            min_size=1,
            max_size=10,
            timeout=5,
            open=False,
            kwargs={"row_factory": dict_row, "connect_timeout": 5},
        )
        pool.open(wait=False)
        app.state.pool = pool
        app.state.redis = redis.Redis.from_url(
            settings.redis_url, socket_timeout=2, socket_connect_timeout=2, decode_responses=True
        )
        event("startup", areas=len(settings.areas))
        yield
        pool.close()
        app.state.redis.close()

    app = FastAPI(title="OutageWatch API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings

    @app.middleware("http")
    async def observe(request: Request, call_next):
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            if path != "/metrics":
                REQUESTS.labels(request.method, path, str(status)).inc()
                LATENCY.labels(request.method, path).observe(time.perf_counter() - start)

    @app.get("/healthz")
    def healthz():
        """Liveness: the process is running. Never checks dependencies."""
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz(request: Request):
        """Readiness: Postgres is reachable and migrated. Redis is reported, not required."""
        try:
            with pool_of(request).connection(timeout=2) as conn:
                conn.execute("SELECT 1 FROM schema_migrations LIMIT 1")
        except Exception as exc:  # any failure means "do not send me traffic"
            return JSONResponse({"status": "not ready", "reason": type(exc).__name__}, 503)
        try:
            redis_of(request).ping()
            redis_state = "up"
        except redis.RedisError:
            redis_state = "down"
        return {"status": "ready", "redis": redis_state}

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(api)
    app.include_router(admin)
    return app


logging.basicConfig(level=logging.INFO, format="%(message)s")
app = create_app()
