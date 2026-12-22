"""PATCH /appointment-requests/{id}: status workflow. Temp DB, auth ENABLED."""
import itertools

import pytest
from sqlalchemy import create_engine, inspect, text

from tests.conftest import CSRF

STATUSES = ["PENDING", "CONFIRMED", "REJECTED", "CANCELLED"]
ALLOWED = {
    ("PENDING", "CONFIRMED"),
    ("PENDING", "REJECTED"),
    ("PENDING", "CANCELLED"),
    ("CONFIRMED", "CANCELLED"),
}
BLOCKED = [p for p in itertools.product(STATUSES, STATUSES) if p not in ALLOWED]


def patch(client, request_id, status, headers=CSRF):
    return client.patch(f"/appointment-requests/{request_id}", json={"status": status}, headers=headers)


# ---------- auth ----------

def test_patch_without_login_is_401(client, make_request):
    req = make_request()
    assert patch(client, req.id, "CONFIRMED").status_code == 401


def test_list_without_login_is_401(client):
    assert client.get("/appointment-requests/").status_code == 401


def test_patch_without_csrf_header_is_403(auth_client, make_request, db):
    req = make_request()
    res = patch(auth_client, req.id, "CONFIRMED", headers={})
    assert res.status_code == 403
    db.refresh(req)
    assert req.status == "PENDING"


def test_patch_with_bearer_token_needs_no_csrf(client, staff_user, login, make_request):
    token = login().json()["access_token"]
    client.cookies.clear()
    req = make_request()
    res = client.patch(
        f"/appointment-requests/{req.id}",
        json={"status": "CONFIRMED"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200


# ---------- 404 / 422 ----------

def test_unknown_request_is_404(auth_client):
    res = patch(auth_client, 9999, "CONFIRMED")
    assert res.status_code == 404
    assert res.json()["detail"] == "Appointment request not found"


@pytest.mark.parametrize("bad", ["DONE", "confirmed", "", None, 3])
def test_bad_status_value_is_422(auth_client, make_request, bad):
    req = make_request()
    assert patch(auth_client, req.id, bad).status_code == 422


def test_missing_body_is_422(auth_client, make_request):
    req = make_request()
    res = auth_client.patch(f"/appointment-requests/{req.id}", json={}, headers=CSRF)
    assert res.status_code == 422


# ---------- transitions ----------

@pytest.mark.parametrize("old,new", sorted(ALLOWED))
def test_allowed_transition_is_200(auth_client, make_request, old, new):
    req = make_request(status=old)
    res = patch(auth_client, req.id, new)
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == req.id
    assert body["status"] == new
    assert body["updated_at"] is not None


@pytest.mark.parametrize("old,new", BLOCKED)
def test_blocked_transition_is_409_and_changes_nothing(auth_client, make_request, db, old, new):
    req = make_request(status=old)
    res = patch(auth_client, req.id, new)
    assert res.status_code == 409
    db.refresh(req)
    assert req.status == old
    assert req.updated_at is None
    assert req.updated_by is None


# ---------- audit fields and list ----------

def test_update_sets_updated_by_and_updated_at(auth_client, staff_user, make_request, db):
    req = make_request()
    assert req.updated_at is None and req.updated_by is None
    assert patch(auth_client, req.id, "CONFIRMED").status_code == 200
    db.refresh(req)
    assert req.status == "CONFIRMED"
    assert req.updated_by == staff_user.id
    assert req.updated_at is not None


def test_updated_by_is_null_when_auth_is_disabled(client, make_request, db, monkeypatch):
    import app.core.security as security

    monkeypatch.setattr(security, "AUTH_ENABLED", False)  # dev user has id 0, not a real row
    req = make_request()
    assert patch(client, req.id, "CONFIRMED", headers={}).status_code == 200
    db.refresh(req)
    assert req.updated_by is None
    assert req.status == "CONFIRMED"


def test_list_returns_updated_at(auth_client, make_request):
    req = make_request()
    before = auth_client.get("/appointment-requests/").json()[0]
    assert before["updated_at"] is None
    patch(auth_client, req.id, "REJECTED")
    after = auth_client.get("/appointment-requests/").json()[0]
    assert after["status"] == "REJECTED"
    assert after["updated_at"] is not None
    assert after["doctor"] == "Doctor Fathima Rahman"


def test_patch_response_matches_list_item(auth_client, make_request):
    req = make_request()
    res = patch(auth_client, req.id, "CONFIRMED").json()
    listed = auth_client.get("/appointment-requests/").json()[0]
    assert res == listed


# ---------- migration script ----------

OLD_SCHEMA = [
    "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255))",
    """CREATE TABLE appointment_requests (
        id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, patient_name VARCHAR,
        doctor VARCHAR, service VARCHAR NOT NULL, preferred_date DATE NOT NULL,
        preferred_time TIME NOT NULL, status VARCHAR NOT NULL, created_at DATETIME NOT NULL)""",
    """INSERT INTO appointment_requests
        (id, patient_id, service, preferred_date, preferred_time, status, created_at)
        VALUES (1, 1, 'Braces', '2026-12-22', '10:00:00', 'PENDING', '2026-12-17 09:00:00')""",
]


def old_db():
    eng = create_engine("sqlite://")
    with eng.begin() as conn:
        for stmt in OLD_SCHEMA:
            conn.execute(text(stmt))
    return eng


def test_migration_adds_columns_and_is_idempotent(capsys):
    from scripts.add_status_columns import migrate

    eng = old_db()
    migrate(eng)
    cols = {c["name"] for c in inspect(eng).get_columns("appointment_requests")}
    assert {"updated_at", "updated_by"} <= cols

    with eng.connect() as conn:
        row = conn.execute(text("SELECT status, updated_at, updated_by FROM appointment_requests")).one()
    assert tuple(row) == ("PENDING", None, None)  # existing data kept

    migrate(eng)  # second run changes nothing and does not fail
    cols_again = [c["name"] for c in inspect(eng).get_columns("appointment_requests")]
    assert cols_again.count("updated_at") == 1 and cols_again.count("updated_by") == 1
    assert "already exist" in capsys.readouterr().out


def test_migration_adds_only_the_missing_column():
    from scripts.add_status_columns import migrate

    eng = old_db()
    with eng.begin() as conn:
        conn.execute(text("ALTER TABLE appointment_requests ADD COLUMN updated_at DATETIME"))
    migrate(eng)
    cols = [c["name"] for c in inspect(eng).get_columns("appointment_requests")]
    assert cols.count("updated_at") == 1 and "updated_by" in cols


def test_migration_on_a_database_without_the_table_does_nothing(capsys):
    from scripts.add_status_columns import migrate

    migrate(create_engine("sqlite://"))
    assert "no appointment_requests table" in capsys.readouterr().out.lower()
