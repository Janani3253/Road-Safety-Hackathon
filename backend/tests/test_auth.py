from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.dependencies import get_current_user, require_roles
from app.core.security import verify_password
from app.models.user import User, UserRole


def register(client, email="janani@example.com", password="StrongPassword123"):
    return client.post(
        "/api/v1/auth/register",
        json={
            "name": "Janani",
            "email": email,
            "phone": "9876543210",
            "password": password,
        },
    )


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_successful_registration(client, db_session):
    response = register(client)

    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "name": "Janani",
        "email": "janani@example.com",
        "phone": "9876543210",
        "role": "public_user",
    }
    user = db_session.query(User).filter_by(email="janani@example.com").one()
    assert user.password_hash != "StrongPassword123"
    assert verify_password("StrongPassword123", user.password_hash)


def test_duplicate_email_registration(client):
    assert register(client).status_code == 201
    response = register(client)
    assert response.status_code == 409
    assert response.json()["detail"] == "An account with this email already exists"


def test_public_registration_cannot_accept_role(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Janani",
            "email": "role@example.com",
            "phone": "9876543210",
            "password": "StrongPassword123",
            "role": "hospital_staff",
        },
    )
    assert response.status_code == 422


def test_successful_login(client):
    assert register(client).status_code == 201
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "janani@example.com", "password": "StrongPassword123"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["role"] == "public_user"


def test_incorrect_password_uses_generic_error(client):
    assert register(client).status_code == 201
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "janani@example.com", "password": "WrongPassword123"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_unknown_email_uses_generic_error(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.com", "password": "WrongPassword123"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_jwt_validation_current_user_and_logout(client):
    assert register(client).status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "janani@example.com", "password": "StrongPassword123"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "janani@example.com"

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 200
    assert logout.json() == {"message": "Logged out successfully"}

    missing = client.get("/api/v1/auth/me")
    assert missing.status_code == 401


def test_expired_token_is_rejected(client, db_session):
    user = User(
        full_name="Expired",
        email="expired@example.com",
        phone_number="9876543210",
        password_hash="unused",
        role=UserRole.public_user,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "role": "public_user",
            "iat": datetime.now(timezone.utc) - timedelta(minutes=2),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert response.status_code == 401


def test_public_user_cannot_access_privileged_dependency(db_session):
    public_user = User(
        full_name="Public",
        email="public@example.com",
        phone_number="9876543210",
        password_hash="unused",
        role=UserRole.public_user,
        is_active=True,
    )
    db_session.add(public_user)
    db_session.commit()
    db_session.refresh(public_user)

    privileged_app = FastAPI()

    @privileged_app.get("/privileged")
    def privileged(
        user: User = Depends(require_roles(UserRole.emergency_operator)),
    ):
        return {"id": user.id}

    privileged_app.dependency_overrides[get_current_user] = lambda: public_user
    with TestClient(privileged_app) as privileged_client:
        response = privileged_client.get("/privileged")

    assert response.status_code == 403
