from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import URL, Engine
from sqlalchemy.orm import Session

import app.models  # Register all the tables with Base.metadata.
from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.database import Base, create_database_engine, get_db
from app.main import app
from app.models import User, UserRole


@pytest.fixture(scope="session")
def test_engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    database_path: Path = tmp_path_factory.mktemp("bugtrack") / "test.db"
    url = URL.create("sqlite", database=str(database_path))
    engine = create_database_engine(str(url))
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(test_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    Base.metadata.create_all(test_engine)
    monkeypatch.setattr(settings, "jwt_secret", SecretStr("bugtrack-testing-key-only-0123456789"))

    def get_test_db() -> Iterator[Session]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        del app.dependency_overrides[get_db]
        Base.metadata.drop_all(test_engine)


@pytest.fixture(scope="session")
def test_password_hash() -> str:
    return hash_password("test-password-123")


@pytest.fixture
def make_user_headers(
    client: TestClient, test_engine: Engine, test_password_hash: str
) -> Callable[[str, UserRole], dict[str, str]]:
    def make_headers(email: str, role: UserRole = UserRole.USER) -> dict[str, str]:
        with Session(test_engine) as db:
            user = User(name=email.split("@")[0], email=email, role=role, password_hash=test_password_hash)
            db.add(user)
            db.commit()
            user_id = user.id

        assert settings.jwt_secret is not None
        token = create_access_token(user_id, settings.jwt_secret.get_secret_value(), 30)
        return {"Authorization": f"Bearer {token}"}

    return make_headers


@pytest.fixture
def reporter_headers(make_user_headers) -> dict[str, str]:
    return make_user_headers("reporter@example.com", UserRole.USER)


@pytest.fixture
def admin_headers(make_user_headers) -> dict[str, str]:
    return make_user_headers("admin@example.com", UserRole.ADMIN)
