import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret"
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.models import User
from app.security import hash_password, create_access_token

@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    def override_db():
        db = TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db] = override_db
    with TestingSession() as db:
        roles = ["DB_ADMIN", "DISPATCHER", "CHECKIN_AGENT", "SECURITY_INSPECTOR", "PASSENGER"]
        for i, role in enumerate(roles, 1):
            db.add(User(id=i, login=role.lower(), password_hash=hash_password("Password123!"), role=role))
        db.commit()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)

def auth(client, role):
    return {"Authorization": "Bearer " + client.post("/auth/login", json={"login": role.lower(), "password": "Password123!"}).json()["access_token"]}
