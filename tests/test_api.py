from tests.conftest import auth
from app.database import get_db
from app.models import Baggage, Inspection, Passenger, Ticket


def test_passenger_account_limits_access_to_linked_profile(client):
    admin = auth(client, "DB_ADMIN")
    passenger = auth(client, "PASSENGER")
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    try:
        db.add_all([
            Passenger(id=101, full_name="Учебный пассажир", passport_no="DEMO-101"),
            Passenger(id=102, full_name="Другой пассажир", passport_no="DEMO-102"),
            Ticket(id=201, passenger_id=101, flight_id=1, ticket_no="T-101"),
            Ticket(id=202, passenger_id=102, flight_id=1, ticket_no="T-102"),
            Baggage(id=301, ticket_id=201, tag_no="B-101", weight_kg=10),
            Baggage(id=302, ticket_id=202, tag_no="B-102", weight_kg=11),
        ])
        db.commit()
    finally:
        session.close()

    url = "/admin/users/5/passenger?passenger_id=101"
    assert client.patch(url, headers=passenger).status_code == 403
    assert client.get("/tickets", headers=passenger).json() == []
    assert client.patch(url, headers=admin).json() == {"passenger_id": 101}
    assert [row["id"] for row in client.get("/tickets", headers=passenger).json()] == [201]
    assert [row["id"] for row in client.get("/baggage", headers=passenger).json()] == [301]

    claim = {"claim_type": "DELAYED", "description": "Учебное обращение"}
    assert client.post("/claims", headers=passenger, json={**claim, "baggage_id": 302}).status_code == 404
    assert client.post("/claims", headers=passenger, json={**claim, "baggage_id": 301}).status_code == 201
    assert [row["baggage_id"] for row in client.get("/claims", headers=passenger).json()] == [301]


def test_inspection_deletion_respects_ownership_and_audits(client):
    admin = auth(client, "DB_ADMIN")
    inspector = auth(client, "SECURITY_INSPECTOR")
    dispatcher = auth(client, "DISPATCHER")
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    try:
        db.add_all([
            Inspection(id=10, passenger_id=1, flight_id=1, inspector_user_id=4, result="PASSED"),
            Inspection(id=11, passenger_id=1, flight_id=1, inspector_user_id=1, result="PASSED"),
        ])
        db.commit()
    finally:
        session.close()

    rows = client.get("/inspections", headers=inspector).json()
    assert {row["id"]: row["can_delete"] for row in rows} == {10: True, 11: False}
    assert client.delete("/inspections/10", headers=dispatcher).status_code == 403
    assert client.delete("/inspections/11", headers=inspector).status_code == 403
    assert client.delete("/inspections/10", headers=inspector).status_code == 204
    assert client.delete("/inspections/10", headers=inspector).status_code == 404
    assert client.delete("/inspections/11", headers=admin).status_code == 204
    assert client.get("/inspections", headers=admin).json() == []
    audit = client.get("/admin/audit", headers=admin).json()
    assert {(item["user_id"], item["record_id"]) for item in audit
            if item["action"] == "DELETE" and item["entity"] == "inspection"} == {(4, 10), (1, 11)}

def test_inspection_rejects_missing_passenger(client):
    inspector = auth(client, "SECURITY_INSPECTOR")
    response = client.post("/inspections", headers=inspector, json={
        "passenger_id": 999, "flight_id": 123, "result": "PASSED",
    })
    assert response.status_code == 404
    assert response.json()["detail"] == "Пассажир не найден"

def test_admin_can_delete_another_user(client):
    admin = auth(client, "DB_ADMIN")
    passenger = auth(client, "PASSENGER")
    assert client.delete("/admin/users/2", headers=passenger).status_code == 403
    assert client.delete("/admin/users/1", headers=admin).status_code == 409
    assert client.delete("/admin/users/2", headers=admin).status_code == 204
    assert client.delete("/admin/users/2", headers=admin).status_code == 404
    assert client.post("/auth/login", json={
        "login": "dispatcher", "password": "Password123!",
    }).status_code == 401

def test_health(client):
    assert client.get("/health").json()["status"] == "ok"

def test_login_and_me(client):
    token = auth(client, "DB_ADMIN")
    assert client.get("/auth/me", headers=token).json()["role"] == "DB_ADMIN"

def test_role_forbidden(client):
    token = auth(client, "PASSENGER")
    assert client.get("/admin/users", headers=token).status_code == 403

def test_admin_can_list_users(client):
    token = auth(client, "DB_ADMIN")
    assert len(client.get("/admin/users", headers=token).json()) == 5

def test_public_flights(client):
    assert client.get("/flights").status_code == 200

def test_inspection_requires_inspector(client):
    token = auth(client, "CHECKIN_AGENT")
    response = client.get("/inspections", headers=token)
    assert response.status_code == 403

def test_passenger_cannot_create_flight(client):
    token = auth(client, "PASSENGER")
    response = client.post("/flights", headers=token, json={})
    assert response.status_code == 403


def test_pdf_report_requires_staff_and_downloads(client):
    passenger = auth(client, "PASSENGER")
    assert client.get("/reports/pdf", headers=passenger).status_code == 403

    admin = auth(client, "DB_ADMIN")
    response = client.get("/reports/pdf", headers=admin)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="airport_report.pdf"'
    assert response.content.startswith(b"%PDF-")
