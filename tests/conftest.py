from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import URL, Engine
from sqlalchemy.orm import Session

import app.models  # Register all the tables with Base.metadata.
from app.core.config import settings
from app.database import Base, create_database_engine, get_db
from app.main import app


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
