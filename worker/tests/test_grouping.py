"""F2 grouping and the closing rules, one rule per test."""

from conftest import add_report, incidents
from worker.grouping import Rules, active_counts, close_stale, process_report, unprocessed_reports

RULES = Rules()


def test_first_report_opens_a_pending_incident(db):
    assert process_report(db, add_report(db), RULES) == "new"
    assert incidents(db) == [
        {
            "id": 1,
            "area": "Molyko",
            "utility": "power",
            "status": "pending",
            "report_count": 1,
            "close_reason": None,
        },
    ]


def test_third_report_confirms_the_incident(db):
    outcomes = [process_report(db, add_report(db, minutes_ago=m), RULES) for m in (30, 20, 10)]
    assert outcomes == ["new", "merged", "confirmed"]
    [incident] = incidents(db)
    assert incident["status"] == "confirmed" and incident["report_count"] == 3


def test_fourth_report_just_merges(db):
    for m in (40, 30, 20):
        process_report(db, add_report(db, minutes_ago=m), RULES)
    assert process_report(db, add_report(db), RULES) == "merged"
    assert incidents(db)[0]["report_count"] == 4


def test_different_area_or_utility_is_a_different_incident(db):
    process_report(db, add_report(db, "Molyko", "power"), RULES)
    process_report(db, add_report(db, "Molyko", "water"), RULES)
    process_report(db, add_report(db, "Muea", "power"), RULES)
    assert len(incidents(db)) == 3


def test_report_outside_the_two_hour_window_starts_a_new_incident(db):
    process_report(db, add_report(db, minutes_ago=200), RULES)
    process_report(db, add_report(db, minutes_ago=0), RULES)
    assert [i["report_count"] for i in incidents(db)] == [1, 1]


def test_report_just_inside_the_window_merges(db):
    process_report(db, add_report(db, minutes_ago=119), RULES)
    assert process_report(db, add_report(db), RULES) == "merged"


def test_closed_incident_is_never_reopened(db):
    process_report(db, add_report(db, minutes_ago=5), RULES)
    db.execute("UPDATE incidents SET status = 'closed', close_reason = 'restored'")
    assert process_report(db, add_report(db), RULES) == "new"
    assert [i["status"] for i in incidents(db)] == ["closed", "pending"]


def test_processing_is_idempotent(db):
    report = add_report(db)
    assert process_report(db, report, RULES) == "new"
    assert process_report(db, report, RULES) == "skipped"
    assert incidents(db)[0]["report_count"] == 1


def test_hidden_and_unknown_reports_are_skipped(db):
    assert process_report(db, add_report(db, hidden=True), RULES) == "skipped"
    assert process_report(db, 9999, RULES) == "skipped"
    assert incidents(db) == []


def test_stale_confirmed_and_expired_pending_incidents_close(db):
    rows = [  # area, utility, status, hours since start, hours since last report
        ("Molyko", "power", "confirmed", 8, 7),
        ("Muea", "power", "confirmed", 8, 1),
        ("Bomaka", "water", "pending", 3, 3),
        ("Bomaka", "power", "pending", 1, 1),
    ]
    for area, utility, status, started, last in rows:
        db.execute(
            "INSERT INTO incidents"
            " (area, utility, status, started_at, last_report_at, report_count)"
            " VALUES (%s, %s, %s, now() - make_interval(hours => %s),"
            " now() - make_interval(hours => %s), 1)",
            (area, utility, status, started, last),
        )
    assert sorted(close_stale(db, RULES)) == ["expired", "stale"]
    states = {(i["area"], i["utility"]): (i["status"], i["close_reason"]) for i in incidents(db)}
    assert states[("Molyko", "power")] == ("closed", "stale")
    assert states[("Muea", "power")] == ("confirmed", None)
    assert states[("Bomaka", "water")] == ("closed", "expired")
    assert states[("Bomaka", "power")] == ("pending", None)


def test_sweep_finds_reports_that_missed_the_queue(db):
    old = add_report(db, minutes_ago=5)
    add_report(db, minutes_ago=0)  # too new: may still be on its way through the queue
    add_report(db, minutes_ago=5, hidden=True)
    assert unprocessed_reports(db, RULES) == [old]


def test_active_counts(db):
    for m in (30, 20, 10):
        process_report(db, add_report(db, minutes_ago=m), RULES)
    process_report(db, add_report(db, "Muea", "water"), RULES)
    assert active_counts(db) == {("power", "confirmed"): 1, ("water", "pending"): 1}
