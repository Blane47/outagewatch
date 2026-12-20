"""F1 report an outage, F5 per-device limit, and what happens when Redis is down."""

from dataclasses import replace

from fastapi.testclient import TestClient

from app.main import create_app


def report(client, device="device-a", **body):
    payload = {"area": "Molyko", "utility": "power", **body}
    return client.post("/api/reports", json=payload, headers={"X-Device-Id": device})


def test_areas_come_from_configuration(client):
    body = client.get("/api/areas").json()
    assert body["areas"] == ["Molyko", "Muea", "Great Soppo"]
    assert body["utilities"] == ["power", "water"]


def test_report_is_saved_and_queued(client, db, queue, settings):
    r = report(client, note="  Whole street dark since 6pm  ")
    assert r.status_code == 202
    report_id = r.json()["id"]

    row = db.execute("SELECT * FROM reports WHERE id = %s", (report_id,)).fetchone()
    assert row["area"] == "Molyko" and row["utility"] == "power"
    assert row["note"] == "Whole street dark since 6pm"
    assert row["incident_id"] is None  # grouping is the worker's job
    assert queue.lrange(settings.queue_key, 0, -1) == [str(report_id)]


def test_device_id_is_stored_only_as_a_hash(client, db):
    report(client, device="my-secret-browser-id")
    stored = db.execute("SELECT device FROM reports").fetchone()["device"]
    assert "my-secret-browser-id" not in stored
    assert len(stored) == 24


def test_empty_note_is_stored_as_null(client, db):
    report(client, note="   ")
    assert db.execute("SELECT note FROM reports").fetchone()["note"] is None


def test_unknown_area_is_rejected(client):
    r = report(client, area="Douala")
    assert r.status_code == 422
    assert "Unknown area" in r.json()["detail"]


def test_bad_utility_is_rejected(client):
    assert report(client, utility="gas").status_code == 422


def test_note_over_140_characters_is_rejected(client):
    assert report(client, note="x" * 141).status_code == 422
    assert report(client, note="x" * 140).status_code == 202


def test_sixth_report_in_an_hour_is_refused(client):
    for _ in range(5):
        assert report(client).status_code == 202
    r = report(client)
    assert r.status_code == 429
    assert 0 < int(r.headers["Retry-After"]) <= 3600


def test_limit_is_per_device(client):
    for _ in range(5):
        report(client, device="device-a")
    assert report(client, device="device-a").status_code == 429
    assert report(client, device="device-b").status_code == 202


def test_without_device_id_the_limit_falls_back_to_the_ip(client):
    for _ in range(5):
        client.post("/api/reports", json={"area": "Muea", "utility": "water"})
    r = client.post("/api/reports", json={"area": "Muea", "utility": "water"})
    assert r.status_code == 429


def test_report_is_still_saved_when_redis_is_down(settings, db):
    broken = replace(settings, redis_url="redis://127.0.0.1:1/0")
    with TestClient(create_app(broken)) as client:
        r = report(client)
        assert r.status_code == 202  # rate limit fails open, enqueue failure is logged
        assert client.get("/readyz").json() == {"status": "ready", "redis": "down"}
    assert db.execute("SELECT count(*) AS n FROM reports").fetchone()["n"] == 1
