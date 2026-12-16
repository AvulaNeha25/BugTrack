import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.models import User


REGISTRATION = {"name": "Maya Patel", "email": "maya@example.com", "password": "test-password-123"}
LOGIN = {"email": REGISTRATION["email"], "password": REGISTRATION["password"]}


def test_register(client: TestClient, test_engine: Engine) -> None:
    response = client.post(
        "/auth/register",
        json={**REGISTRATION, "email": "Maya@Example.com", "role": "admin"},
    )

    assert response.status_code == 201
    user = response.json()
    assert user["name"] == REGISTRATION["name"]
    assert user["email"] == REGISTRATION["email"]
    assert user["role"] == "user"
    assert user["is_active"] is True
    assert "password" not in user
    assert "password_hash" not in user
    with Session(test_engine) as db:
        stored_user = db.get(User, user["id"])
        assert stored_user is not None
        assert bcrypt.checkpw(REGISTRATION["password"].encode(), stored_user.password_hash.encode())


def test_duplicate_email(client: TestClient) -> None:
    assert client.post("/auth/register", json=REGISTRATION).status_code == 201

    response = client.post("/auth/register", json={**REGISTRATION, "email": "MAYA@example.com"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Email is already registered"}


def test_login_and_me(client: TestClient) -> None:
    registered = client.post("/auth/register", json=REGISTRATION)
    assert registered.status_code == 201

    response = client.post("/auth/login", json={**LOGIN, "email": "MAYA@example.com"})

    assert response.status_code == 200
    token = response.json()
    assert token["token_type"] == "bearer"
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token['access_token']}"})
    assert me.status_code == 200
    assert me.json() == registered.json()


def test_wrong_password(client: TestClient) -> None:
    assert client.post("/auth/register", json=REGISTRATION).status_code == 201

    response = client.post("/auth/login", json={**LOGIN, "password": "wrong-password"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("headers", "detail"),
    [
        ({}, "Bearer token required"),
        ({"Authorization": "Bearer invalid-token"}, "Invalid or expired token"),
    ],
    ids=["no-token", "invalid-token"],
)
def test_me_requires_valid_token(
    client: TestClient, headers: dict[str, str], detail: str
) -> None:
    response = client.get("/auth/me", headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": detail}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_rejects_expired_token(client: TestClient) -> None:
    registered = client.post("/auth/register", json=REGISTRATION)
    assert registered.status_code == 201
    assert settings.jwt_secret is not None
    token = create_access_token(registered.json()["id"], settings.jwt_secret.get_secret_value(), -1)

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired token"}


def test_inactive_user_cannot_log_in_or_reuse_token(client: TestClient, test_engine: Engine) -> None:
    registered = client.post("/auth/register", json=REGISTRATION)
    assert registered.status_code == 201
    token = client.post("/auth/login", json=LOGIN).json()["access_token"]
    with Session(test_engine) as db:
        user = db.scalar(select(User).where(User.email == LOGIN["email"]))
        assert user is not None
        user.is_active = False
        db.commit()

    assert client.post("/auth/login", json=LOGIN).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_password_validation_does_not_echo_input(client: TestClient) -> None:
    password = "é" * 37
    response = client.post("/auth/register", json={**REGISTRATION, "password": password})

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "password"]
    assert "72 bytes" in error["msg"]
    assert "input" not in error
    assert password not in response.text
