"""The grouping rules (F2) and the closing rules (F4), as plain database functions.

Kept free of Redis and of the main loop so each rule can be tested on its own.

Rules:
  * Reports for the same area and utility within the merge window (2 h) join one incident.
  * An incident is "pending" until it has 3 reports, then "confirmed" (shown on the board).
  * A confirmed incident with no new report for 6 h is closed as "stale".
  * A pending incident with no new report within the merge window is closed as "expired".
  (Closing after 3 "It's back" votes happens in the API, at the moment of the third vote.)
"""

from dataclasses import dataclass

import psycopg


@dataclass(frozen=True)
class Rules:
    merge_window_minutes: int = 120
    confirm_threshold: int = 3
    stale_hours: int = 6
    sweep_after_seconds: int = 30


def process_report(conn: psycopg.Connection, report_id: int, rules: Rules) -> str:
    """Attach one report to an incident. Returns new, merged, confirmed or skipped.

    Safe to call twice for the same report and safe with several workers running:
      * FOR UPDATE SKIP LOCKED on the report: only one worker handles a given report.
      * an advisory lock per area+utility: two workers cannot both create a new
        incident for Molyko/power at the same moment.
    """
    with conn.transaction():
        report = conn.execute(
            "SELECT id, area, utility, created_at FROM reports"
            " WHERE id = %s AND incident_id IS NULL AND NOT hidden"
            " FOR UPDATE SKIP LOCKED",
            (report_id,),
        ).fetchone()
        if report is None:
            return "skipped"  # already grouped, hidden, being handled elsewhere, or unknown

        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"{report['area']}|{report['utility']}",),
        )
        params = {
            "area": report["area"],
            "utility": report["utility"],
            "t": report["created_at"],
            "w": rules.merge_window_minutes,
        }
        incident = conn.execute(
            """
            SELECT id, status, report_count FROM incidents
            WHERE area = %(area)s AND utility = %(utility)s AND status <> 'closed'
              AND %(t)s BETWEEN started_at - make_interval(mins => %(w)s)
                            AND last_report_at + make_interval(mins => %(w)s)
            ORDER BY last_report_at DESC
            LIMIT 1
            """,
            params,
        ).fetchone()

        if incident is None:
            status = "confirmed" if rules.confirm_threshold <= 1 else "pending"
            incident_id = conn.execute(
                "INSERT INTO incidents (area, utility, status, started_at, last_report_at,"
                " report_count, confirmed_at)"
                " VALUES (%(area)s, %(utility)s, %(status)s, %(t)s, %(t)s, 1,"
                " CASE WHEN %(status)s = 'confirmed' THEN now() END)"
                " RETURNING id",
                {**params, "status": status},
            ).fetchone()["id"]
            outcome = "new"
        else:
            confirm = (
                incident["status"] == "pending"
                and incident["report_count"] + 1 >= rules.confirm_threshold
            )
            conn.execute(
                """
                UPDATE incidents SET
                    report_count   = report_count + 1,
                    started_at     = LEAST(started_at, %(t)s),
                    last_report_at = GREATEST(last_report_at, %(t)s),
                    status         = CASE WHEN %(confirm)s THEN 'confirmed' ELSE status END,
                    confirmed_at   = CASE WHEN %(confirm)s THEN now() ELSE confirmed_at END
                WHERE id = %(id)s
                """,
                {"t": report["created_at"], "confirm": confirm, "id": incident["id"]},
            )
            incident_id = incident["id"]
            outcome = "confirmed" if confirm else "merged"

        conn.execute("UPDATE reports SET incident_id = %s WHERE id = %s", (incident_id, report_id))
    return outcome


def close_stale(conn: psycopg.Connection, rules: Rules) -> list[str]:
    """Close incidents nobody has reported for a while. Returns one reason per closure."""
    with conn.transaction():
        rows = conn.execute(
            """
            UPDATE incidents SET
                status = 'closed',
                closed_at = now(),
                close_reason = CASE WHEN status = 'pending' THEN 'expired' ELSE 'stale' END
            WHERE (status = 'confirmed'
                   AND last_report_at < now() - make_interval(hours => %(h)s))
               OR (status = 'pending'
                   AND last_report_at < now() - make_interval(mins => %(w)s))
            RETURNING close_reason
            """,
            {"h": rules.stale_hours, "w": rules.merge_window_minutes},
        ).fetchall()
    return [row["close_reason"] for row in rows]


def unprocessed_reports(conn: psycopg.Connection, rules: Rules, limit: int = 200) -> list[int]:
    """Reports saved but never grouped: the queue message was lost or Redis was down."""
    rows = conn.execute(
        "SELECT id FROM reports"
        " WHERE incident_id IS NULL AND NOT hidden"
        "   AND created_at < now() - make_interval(secs => %s)"
        " ORDER BY id LIMIT %s",
        (rules.sweep_after_seconds, limit),
    ).fetchall()
    return [row["id"] for row in rows]


def active_counts(conn: psycopg.Connection) -> dict[tuple[str, str], int]:
    rows = conn.execute(
        "SELECT utility, status, count(*) AS n FROM incidents"
        " WHERE status <> 'closed' GROUP BY utility, status"
    ).fetchall()
    return {(row["utility"], row["status"]): row["n"] for row in rows}
