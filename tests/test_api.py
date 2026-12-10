from tests.conftest import auth
from datetime import datetime, timedelta, timezone
from app.database import get_db
from app.models import Aircraft, Airport, Baggage, Flight, Inspection, Passenger, PassengerAccount, Ticket


PROFILE = {
    "full_name": "Учебный Пассажир",
    "email": "passenger@example.org",
    "phone": "+7 (900) 000-00-01",
    "passport_no": "DEMO-101",
}


def test_passenger_manages_only_own_profile(client):
    passenger = auth(client, "PASSENGER")
    dispatcher = auth(client, "DISPATCHER")
    url = "/passenger/profile"
    assert client.get(url, headers=passenger).json()["complete"] is False
    assert client.get(url, headers=dispatcher).status_code == 403
    assert client.put(url, headers=passenger, json={**PROFILE, "phone": "........"}).status_code == 422
    assert client.put(url, headers=passenger, json=PROFILE).json() == {**PROFILE, "complete": True}

    admin = auth(client, "DB_ADMIN")
    created = client.post("/admin/users", headers=admin, json={
        "login": "another", "password": "Password123!", "role": "PASSENGER",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={"login": "another", "password": "Password123!"})
    another = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.put(url, headers=another, json=PROFILE).status_code == 409
    assert client.get(url, headers=another).json()["passport_no"] == ""

    updated = {**PROFILE, "email": "updated@example.org"}
    assert client.put(url, headers=passenger, json=updated).json() == {**updated, "complete": True}
    assert client.get(url, headers=passenger).json()["email"] == updated["email"]


def test_admin_backup_restore_and_session_invalidation(client):
    admin = auth(client, "DB_ADMIN")
    passenger = auth(client, "PASSENGER")
    backup_url = "/admin/database/backup"
    restore_url = "/admin/database/restore"
    assert client.post(backup_url, headers=passenger).status_code == 403
    snapshot = client.post(backup_url, headers=admin)
    assert snapshot.status_code == 200 and snapshot.headers["cache-control"] == "no-store"
    assert client.post(restore_url, headers=passenger, content=snapshot.content).status_code == 403
    create = client.post("/admin/users", headers=admin, json={
        "login": "afterbackup", "password": "Test-password-123", "role": "DISPATCHER",
    })
    assert create.status_code == 201
    assert client.post(restore_url, headers=admin, content=snapshot.content + b"x").status_code == 422
    assert any(row["login"] == "afterbackup" for row in client.get("/admin/users", headers=admin).json())
    assert client.post(restore_url, headers=admin, content=snapshot.content).status_code == 204
    assert client.get("/auth/me", headers=admin).status_code == 401
    assert client.get("/auth/me", headers=passenger).status_code == 401
    new_admin = auth(client, "DB_ADMIN")
    assert all(row["login"] != "afterbackup" for row in client.get("/admin/users", headers=new_admin).json())
    assert client.get("/admin/audit", headers=new_admin).json()[0]["action"] == "RESTORE_DATABASE"


def test_passenger_books_and_checks_in_only_own_ticket(client):
    passenger = auth(client, "PASSENGER")
    departure = datetime.now(timezone.utc) + timedelta(days=1)
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    try:
        db.add_all([
            Airport(id=1, iata_code="SVO", name="Шереметьево", city="Москва"),
            Passenger(id=101, full_name="Учебный пассажир", passport_no="DEMO-101"),
            PassengerAccount(user_id=5, passenger_id=101),
            Aircraft(id=1, airline_id=1, registration_no="TEST-001", model="Учебный", seat_capacity=2,
                     max_takeoff_mass_kg=1000),
            Flight(id=1, aircraft_id=1, airline_id=1, departure_airport_id=1, arrival_airport_id=2,
                   flight_no="SU001", destination="Казань", scheduled_departure=departure,
                   scheduled_arrival=departure + timedelta(hours=2), status="PLANNED"),
            Ticket(id=201, passenger_id=102, flight_id=1, ticket_no="T-102"),
        ])
        db.commit()
    finally:
        session.close()
    booking = client.post("/tickets", headers=passenger, json={"flight_id": 1})
    assert booking.status_code == 201
    ticket = {"ticket_id": booking.json()["id"], "seat_no": "12a"}
    pdf_url = f"/tickets/{ticket['ticket_id']}/boarding-pass/pdf"
    assert client.get(pdf_url, headers=passenger).status_code == 404
    assert client.post("/tickets", headers=passenger, json={"flight_id": 1}).status_code == 409
    assert client.post("/check-in", headers=passenger, json={**ticket, "ticket_id": 201}).status_code == 404
    dispatcher = auth(client, "DISPATCHER")
    assert client.patch("/flights/1/status?new_status=CHECKIN_OPEN", headers=dispatcher).status_code == 200
    assert client.post("/check-in", headers=passenger, json=ticket).status_code == 422
    assert client.put("/passenger/profile", headers=passenger, json=PROFILE).status_code == 200
    result = client.post("/check-in", headers=passenger, json=ticket)
    assert result.status_code == 200
    assert result.json()["seat_no"] == "12A"
    assert client.get("/tickets", headers=passenger).json()[0]["boarding_pass_code"] == result.json()["boarding_pass_code"]
    agent = auth(client, "CHECKIN_AGENT")
    ticket_option = next(row for row in client.get("/tickets", headers=agent).json() if row["id"] == ticket["ticket_id"])
    assert ticket_option["ticket_no"] == booking.json()["ticket_no"]
    assert ticket_option["passenger_name"] == PROFILE["full_name"]
    assert ticket_option["flight_no"] == "SU001"
    accepted = client.post("/baggage", headers=agent, json={
        "ticket_id": str(ticket_option["id"]), "tag_no": "DEMO-BAG-001", "weight_kg": 17,
    })
    assert accepted.status_code == 201
    assert client.get("/baggage", headers=passenger).json()[0]["tag_no"] == "DEMO-BAG-001"
    pdf = client.get(pdf_url, headers=passenger)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["cache-control"] == "no-store"
    assert client.get(pdf_url, headers=dispatcher).status_code == 403
    admin = auth(client, "DB_ADMIN")
    assert client.post("/admin/users", headers=admin, json={
        "login": "otherpdf", "password": "Password123!", "role": "PASSENGER",
    }).status_code == 201
    login = client.post("/auth/login", json={"login": "otherpdf", "password": "Password123!"})
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get(pdf_url, headers=other).status_code == 404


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
    baggage = client.get("/baggage", headers=passenger).json()
    assert [(row["id"], row["tag_no"], row["ticket_no"]) for row in baggage] == [(301, "B-101", "T-101")]
    agent = auth(client, "CHECKIN_AGENT")
    assert {row["ticket_no"] for row in client.get("/baggage", headers=agent).json()} == {"T-101", "T-102"}

    claim = {"claim_type": "DELAYED", "description": "Учебное обращение"}
    assert client.post("/claims", headers=passenger, json={**claim, "baggage_id": 302}).status_code == 404
    assert client.post("/claims", headers=passenger, json={**claim, "baggage_id": "301"}).status_code == 201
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
