import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.models import Bug, User, UserRole


BUG = {
    "title": "Export button is disabled",
    "description": "Select a row in the report. Export stays disabled.",
    "priority": "HIGH",
}
EDITED_BUG = {
    "title": "Export is disabled for archived reports",
    "description": "The same steps work for current reports.",
    "priority": "LOW",
}


@pytest.fixture
def reporter_headers(make_user_headers) -> dict[str, str]:
    return make_user_headers("reporter@example.com", UserRole.USER)


@pytest.fixture
def admin_headers(make_user_headers) -> dict[str, str]:
    return make_user_headers("admin@example.com", UserRole.ADMIN)


@pytest.fixture
def bug_id(client: TestClient, reporter_headers: dict[str, str]) -> int:
    response = client.post("/bugs", json=BUG, headers=reporter_headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_create_bug(client: TestClient, reporter_headers: dict[str, str], test_engine: Engine) -> None:
    response = client.post("/bugs", json=BUG, headers=reporter_headers)

    assert response.status_code == 201
    bug = response.json()
    assert {field: bug[field] for field in BUG} == BUG
    assert bug["status"] == "OPEN"
    assert bug["assigned_to"] is None
    assert bug["resolved_at"] is None
    with Session(test_engine) as db:
        assert bug["reported_by"] == db.scalar(
            select(User.id).where(User.email == "reporter@example.com")
        )


def test_get_bug(client: TestClient, bug_id: int, make_user_headers) -> None:
    viewer = make_user_headers("viewer@example.com", UserRole.USER)

    response = client.get(f"/bugs/{bug_id}", headers=viewer)

    assert response.status_code == 200
    assert response.json()["id"] == bug_id
    assert response.json()["title"] == BUG["title"]


def test_get_missing_bug(client: TestClient, reporter_headers: dict[str, str]) -> None:
    response = client.get("/bugs/404", headers=reporter_headers)

    assert response.status_code == 404
    assert response.json() == {"detail": "Bug not found"}


def test_list_bugs(client: TestClient, bug_id: int, reporter_headers: dict[str, str]) -> None:
    second = client.post("/bugs", json={**BUG, "title": "Another bug"}, headers=reporter_headers)
    assert second.status_code == 201

    response = client.get("/bugs", headers=reporter_headers)

    assert response.status_code == 200
    assert [bug["id"] for bug in response.json()] == [second.json()["id"], bug_id]


@pytest.mark.parametrize("actor", ["reporter_headers", "admin_headers"])
def test_update_bug(client: TestClient, bug_id: int, actor: str, request: pytest.FixtureRequest) -> None:
    headers = request.getfixturevalue(actor)

    response = client.put(f"/bugs/{bug_id}", json=EDITED_BUG, headers=headers)

    assert response.status_code == 200
    bug = response.json()
    assert {field: bug[field] for field in EDITED_BUG} == EDITED_BUG
    assert bug["status"] == "OPEN"
    assert client.get(f"/bugs/{bug_id}", headers=headers).json() == bug


def test_user_cannot_edit_another_users_bug(client: TestClient, bug_id: int, make_user_headers) -> None:
    other_user = make_user_headers("other@example.com", UserRole.USER)

    response = client.put(f"/bugs/{bug_id}", json=EDITED_BUG, headers=other_user)

    assert response.status_code == 403
    assert client.get(f"/bugs/{bug_id}", headers=other_user).json()["title"] == BUG["title"]


def test_soft_delete_hides_bug(
    client: TestClient, bug_id: int, admin_headers: dict[str, str], test_engine: Engine
) -> None:
    response = client.delete(f"/bugs/{bug_id}", headers=admin_headers)

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/bugs/{bug_id}", headers=admin_headers).status_code == 404
    assert client.put(f"/bugs/{bug_id}", json=EDITED_BUG, headers=admin_headers).status_code == 404
    assert client.delete(f"/bugs/{bug_id}", headers=admin_headers).status_code == 404
    assert client.get("/bugs", headers=admin_headers).json() == []
    with Session(test_engine) as db:
        deleted_bug = db.get(Bug, bug_id)
        assert deleted_bug is not None
        assert deleted_bug.is_deleted is True


def test_reporter_cannot_delete_bug(
    client: TestClient, bug_id: int, reporter_headers: dict[str, str]
) -> None:
    response = client.delete(f"/bugs/{bug_id}", headers=reporter_headers)

    assert response.status_code == 403
    assert response.json() == {"detail": "Admin access required"}
    assert client.get(f"/bugs/{bug_id}", headers=reporter_headers).status_code == 200


def test_invalid_priority(client: TestClient, reporter_headers: dict[str, str]) -> None:
    response = client.post("/bugs", json={**BUG, "priority": "URGENT"}, headers=reporter_headers)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "priority"]


def test_bug_routes_require_authentication(client: TestClient) -> None:
    response = client.get("/bugs")

    assert response.status_code == 401
    assert response.json() == {"detail": "Bearer token required"}
