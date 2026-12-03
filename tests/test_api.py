from tests.conftest import auth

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
