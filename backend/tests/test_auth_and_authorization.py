from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import get_db
from app.db.models import (
    Appointment,
    Base,
    Organization,
    Service,
    User,
    UserRole,
)
from app.main import app

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client():
    Base.metadata.create_all(bind=engine)
    session = TestingSession()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, session
    app.dependency_overrides.clear()
    session.close()
    Base.metadata.drop_all(bind=engine)


def create_account(client, name, email):
    response = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "a-secure-password"},
    )
    assert response.status_code == 201
    login_response = client.post(
        "/auth/login",
        json={"email": email, "password": "a-secure-password"},
    )
    assert login_response.status_code == 200
    return {"Authorization": f"Bearer {login_response.json()['access_token']}"}


def create_service(session):
    organization = Organization(name="Test Clinic", description="Test fixture")
    session.add(organization)
    session.flush()
    service = Service(
        organization_id=organization.id,
        name="Consultation",
        description="Test service",
        duration_minutes=30,
        price=250,
    )
    session.add(service)
    session.commit()
    return service


def test_registration_normalizes_email_and_never_returns_password(client):
    http, session = client
    response = http.post(
        "/auth/register",
        json={"name": "Demo User", "email": "DEMO@example.com", "password": "a-secure-password"},
    )
    assert response.status_code == 201
    assert response.json()["email"] == "demo@example.com"
    assert "password_hash" not in response.json()
    assert session.query(User).one().password_hash != "a-secure-password"


def test_customer_cannot_create_organization(client):
    http, _ = client
    headers = create_account(http, "Demo User", "demo@example.com")
    response = http.post("/organizations/", json={"name": "Nope"}, headers=headers)
    assert response.status_code == 403


def test_admin_can_create_organization(client):
    http, session = client
    headers = create_account(http, "Demo User", "demo@example.com")
    user = session.query(User).one()
    user.role = UserRole.ADMIN
    session.commit()
    response = http.post("/organizations/", json={"name": "Showcase"}, headers=headers)
    assert response.status_code == 201
    assert response.json()["name"] == "Showcase"


def test_registration_rejects_short_password(client):
    http, _ = client
    response = http.post(
        "/auth/register",
        json={"name": "Demo", "email": "demo@example.com", "password": "short"},
    )
    assert response.status_code == 422


def test_customer_can_book_and_overlapping_booking_is_rejected(client):
    http, session = client
    customer_headers = create_account(http, "Customer One", "customer1@example.com")
    other_headers = create_account(http, "Customer Two", "customer2@example.com")
    service = create_service(session)
    start = datetime.now(timezone.utc) + timedelta(days=2)
    request = {"service_id": service.id, "start_time": start.isoformat()}

    booked = http.post("/appointments/", json=request, headers=customer_headers)
    assert booked.status_code == 201
    assert booked.json()["status"] == "booked"
    assert session.query(Appointment).count() == 1

    conflict = http.post("/appointments/", json=request, headers=other_headers)
    assert conflict.status_code == 409
    assert len(http.get("/appointments/", headers=customer_headers).json()) == 1


def test_customer_queue_entry_can_be_called_and_completed_by_staff(client):
    http, session = client
    customer_headers = create_account(http, "Queue Customer", "queue-customer@example.com")
    staff_headers = create_account(http, "Staff Member", "staff@example.com")
    staff = session.query(User).filter_by(email="staff@example.com").one()
    staff.role = UserRole.STAFF
    service = create_service(session)
    staff.organization_id = service.organization_id
    session.commit()

    joined = http.post("/queue/join", json={"service_id": service.id}, headers=customer_headers)
    assert joined.status_code == 201
    token = joined.json()["token_number"]

    called = http.post(f"/queue/{service.id}/next", headers=staff_headers)
    assert called.status_code == 200
    assert called.json()["token_number"] == token
    assert called.json()["status"] == "serving"

    completed = http.post(
        f"/queue/entry/{joined.json()['id']}/complete",
        headers=staff_headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

def test_staff_cannot_read_another_organizations_queue(client):
    http, session = client
    staff_headers = create_account(http, "Staff Member", "scope-staff@example.com")
    staff = session.query(User).filter_by(email="scope-staff@example.com").one()
    staff.role = UserRole.STAFF
    staff_org_service = create_service(session)
    staff.organization_id = staff_org_service.organization_id
    other_service = create_service(session)
    session.commit()

    response = http.get(
        f"/queue/{other_service.id}/status",
        headers=staff_headers,
    )
    assert response.status_code == 403
