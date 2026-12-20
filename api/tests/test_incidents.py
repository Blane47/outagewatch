"""F3 live board, F4 "It's back", F6 admin hide, plus health and metrics."""

from conftest import make_incident

ADMIN = {"Authorization": "Bearer test-only-admin-token"}


def back(client, incident_id, device):
    return client.post(f"/api/incidents/{incident_id}/restored", headers={"X-Device-Id": device})


def test_health_and_readiness(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready", "redis": "up"}


def test_board_shows_confirmed_incidents_only_by_default(client, db):
    confirmed = make_incident(db, area="Molyko")
    make_incident(db, area="Muea", status="pending", reports=1)
    make_incident(db, area="Great Soppo", status="closed")

    board = client.get("/api/incidents").json()["incidents"]
    assert [i["id"] for i in board] == [confirmed]
    assert board[0]["duration_minutes"] == 40
    assert board[0]["report_count"] == 3

    with_pending = client.get("/api/incidents", params={"include_pending": True}).json()
    assert {i["status"] for i in with_pending["incidents"]} == {"confirmed", "pending"}


def test_board_filters_by_area_and_utility(client, db):
    make_incident(db, area="Molyko", utility="power")
    make_incident(db, area="Molyko", utility="water")
    make_incident(db, area="Muea", utility="power")
    r = client.get("/api/incidents", params={"area": "Molyko", "utility": "water"})
    assert [(i["area"], i["utility"]) for i in r.json()["incidents"]] == [("Molyko", "water")]


def test_board_shows_latest_visible_notes(client, db):
    incident = make_incident(db)
    for note, hidden in [("first", False), ("spam spam", True), ("transformer blew", False)]:
        db.execute(
            "INSERT INTO reports (area, utility, note, device, incident_id, hidden)"
            " VALUES ('Molyko', 'power', %s, 'x', %s, %s)",
            (note, incident, hidden),
        )
    notes = client.get("/api/incidents").json()["incidents"][0]["notes"]
    assert "spam spam" not in notes
    assert set(notes) == {"first", "transformer blew"}


def test_three_back_votes_close_the_incident(client, db):
    incident = make_incident(db)
    assert back(client, incident, "a").json() == {
        "id": incident,
        "status": "confirmed",
        "restored_count": 1,
        "counted": True,
    }
    back(client, incident, "b")
    third = back(client, incident, "c").json()
    assert third["status"] == "closed"

    row = db.execute("SELECT close_reason, closed_at FROM incidents").fetchone()
    assert row["close_reason"] == "restored" and row["closed_at"] is not None
    assert client.get("/api/incidents").json()["incidents"] == []


def test_a_device_can_vote_back_only_once(client, db):
    incident = make_incident(db)
    back(client, incident, "a")
    again = back(client, incident, "a").json()
    assert again["counted"] is False and again["restored_count"] == 1


def test_back_vote_on_closed_or_missing_incident(client, db):
    closed = make_incident(db, status="closed")
    assert back(client, closed, "a").status_code == 409
    assert back(client, 999, "a").status_code == 404


def test_admin_needs_the_token(client):
    assert client.get("/api/admin/reports").status_code == 401
    wrong = {"Authorization": "Bearer nope"}
    assert client.get("/api/admin/reports", headers=wrong).status_code == 401
    assert client.get("/api/admin/reports", headers=ADMIN).status_code == 200


def test_admin_is_switched_off_without_a_token(settings):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(replace(settings, admin_token=None))) as c:
        assert c.get("/api/admin/reports", headers=ADMIN).status_code == 404


def test_hiding_spam_takes_it_out_of_the_count(client, db):
    incident = make_incident(db, reports=3)
    spam = db.execute(
        "INSERT INTO reports (area, utility, note, device, incident_id)"
        " VALUES ('Molyko', 'power', 'buy followers', 'x', %s) RETURNING id",
        (incident,),
    ).fetchone()["id"]

    r = client.post(f"/api/admin/reports/{spam}/hide", headers=ADMIN)
    assert r.json()["changed"] is True
    row = db.execute("SELECT status, report_count FROM incidents").fetchone()
    assert row == {"status": "pending", "report_count": 2}  # below 3: no longer confirmed

    again = client.post(f"/api/admin/reports/{spam}/hide", headers=ADMIN).json()
    assert again["changed"] is False
    assert client.post("/api/admin/reports/999/hide", headers=ADMIN).status_code == 404


def test_metrics_are_exposed(client):
    client.get("/api/areas")
    text = client.get("/metrics").text
    assert 'outagewatch_http_requests_total{method="GET",route="/api/areas",status="200"}' in text
    assert "outagewatch_http_request_duration_seconds_bucket" in text
