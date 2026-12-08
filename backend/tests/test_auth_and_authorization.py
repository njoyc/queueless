import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import get_db
from app.db.models import Base, User, UserRole
from app.main import app

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

@pytest.fixture()
def client():
    Base.metadata.create_all(bind=engine)
    session = TestingSession()
    def override_get_db():
        try:
            yield session
        finally:
            pass
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, session
    app.dependency_overrides.clear()
    session.close()
    Base.metadata.drop_all(bind=engine)


def register(client):
    return client.post("/auth/register", json={"name": "Demo User", "email": "DEMO@example.com", "password": "a-secure-password"})


def login(client):
    return client.post("/auth/login", json={"email": "demo@example.com", "password": "a-secure-password"})


def test_registration_normalizes_email_and_never_returns_password(client):
    http, session = client
    response = register(http)
    assert response.status_code == 201
    assert response.json()["email"] == "demo@example.com"
    assert "password_hash" not in response.json()
    assert session.query(User).one().password_hash != "a-secure-password"


def test_customer_cannot_create_organization(client):
    http, _ = client
    register(http)
    token = login(http).json()["access_token"]
    response = http.post("/organizations/", json={"name": "Nope"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_admin_can_create_organization(client):
    http, session = client
    register(http)
    user = session.query(User).one()
    user.role = UserRole.ADMIN
    session.commit()
    token = login(http).json()["access_token"]
    response = http.post("/organizations/", json={"name": "Showcase"}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 201
    assert response.json()["name"] == "Showcase"


def test_registration_rejects_short_password(client):
    http, _ = client
    response = http.post("/auth/register", json={"name": "Demo", "email": "demo@example.com", "password": "short"})
    assert response.status_code == 422
