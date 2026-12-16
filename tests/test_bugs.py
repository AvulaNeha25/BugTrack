from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.models import Bug, BugStatus, User, UserRole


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
    assert client.patch(
        f"/bugs/{bug_id}/status", json={"status": "IN_PROGRESS"}, headers=admin_headers
    ).status_code == 404
    assert client.patch(
        f"/bugs/{bug_id}/assign", json={"assigned_to": None}, headers=admin_headers
    ).status_code == 404
    assert client.get(f"/bugs/{bug_id}/history", headers=admin_headers).status_code == 404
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

@pytest.mark.parametrize("initial", list(BugStatus))
@pytest.mark.parametrize("target", list(BugStatus))
def test_status_transition(
    client: TestClient,
    bug_id: int,
    reporter_headers: dict[str, str],
    test_engine: Engine,
    initial: BugStatus,
    target: BugStatus,
) -> None:
    allowed = {
        ("OPEN", "IN_PROGRESS"),
        ("IN_PROGRESS", "OPEN"),
        ("IN_PROGRESS", "RESOLVED"),
        ("RESOLVED", "CLOSED"),
        ("RESOLVED", "OPEN"),
        ("CLOSED", "OPEN"),
    }
    resolved_at = datetime(2026, 1, 1) if initial in {"RESOLVED", "CLOSED"} else None
    with Session(test_engine) as db:
        bug = db.get(Bug, bug_id)
        assert bug is not None
        bug.status = initial
        bug.resolved_at = resolved_at
        db.commit()

    response = client.patch(
        f"/bugs/{bug_id}/status", json={"status": target}, headers=reporter_headers
    )
    detail = client.get(f"/bugs/{bug_id}", headers=reporter_headers).json()
    history = client.get(f"/bugs/{bug_id}/history", headers=reporter_headers).json()

    if (initial, target) not in allowed:
        assert response.status_code == 400
        assert response.json() == {"detail": f"Cannot change status from {initial} to {target}"}
        assert detail["status"] == initial
        assert [event["action"] for event in history] == ["CREATED"]
        return

    assert response.status_code == 200
    assert response.json() == detail
    assert detail["status"] == target
    if target == "RESOLVED":
        assert datetime.fromisoformat(detail["resolved_at"]) >= datetime.fromisoformat(
            detail["created_at"]
        )
    elif target == "CLOSED":
        assert resolved_at is not None
        assert detail["resolved_at"] == resolved_at.isoformat()
    else:
        assert detail["resolved_at"] is None

    assert [event["action"] for event in history] == ["CREATED", "STATUS_CHANGED"]
    assert history[-1]["old_value"] == initial
    assert history[-1]["new_value"] == target
    assert history[-1]["bug_id"] == bug_id
    assert history[-1]["changed_by"] == detail["reported_by"]


def test_unrelated_user_cannot_change_status(
    client: TestClient, bug_id: int, make_user_headers
) -> None:
    unrelated = make_user_headers("unrelated@example.com", UserRole.USER)

    response = client.patch(f"/bugs/{bug_id}/status", json={"status": "IN_PROGRESS"}, headers=unrelated)

    assert response.status_code == 403
    assert client.get(f"/bugs/{bug_id}", headers=unrelated).json()["status"] == "OPEN"


def test_assign_and_clear(
    client: TestClient, bug_id: int, admin_headers: dict[str, str], make_user_headers
) -> None:
    assignee = make_user_headers("assignee@example.com", UserRole.USER)
    assignee_id = client.get("/auth/me", headers=assignee).json()["id"]
    admin_id = client.get("/auth/me", headers=admin_headers).json()["id"]
    url = f"/bugs/{bug_id}/assign"

    assigned = client.patch(url, json={"assigned_to": assignee_id}, headers=admin_headers)
    repeated = client.patch(url, json={"assigned_to": assignee_id}, headers=admin_headers)
    started = client.patch(f"/bugs/{bug_id}/status", json={"status": "IN_PROGRESS"}, headers=assignee)
    cleared = client.patch(url, json={"assigned_to": None}, headers=admin_headers)
    forbidden = client.patch(f"/bugs/{bug_id}/status", json={"status": "RESOLVED"}, headers=assignee)
    resolved = client.patch(f"/bugs/{bug_id}/status", json={"status": "RESOLVED"}, headers=admin_headers)

    assert assigned.status_code == repeated.status_code == 200
    assert assigned.json()["assigned_to"] == assignee_id
    assert started.status_code == 200
    assert cleared.status_code == 200
    assert cleared.json()["assigned_to"] is None
    assert forbidden.status_code == 403
    assert resolved.status_code == 200

    history = client.get(f"/bugs/{bug_id}/history", headers=admin_headers).json()
    assignments = [event for event in history if event["action"] == "ASSIGNED"]
    assert [(event["old_value"], event["new_value"]) for event in assignments] == [
        (None, str(assignee_id)),
        (str(assignee_id), None),
    ]
    assert all(event["changed_by"] == admin_id for event in assignments)
    status_changes = [event for event in history if event["action"] == "STATUS_CHANGED"]
    assert [event["changed_by"] for event in status_changes] == [assignee_id, admin_id]


def test_reporter_cannot_assign(
    client: TestClient, bug_id: int, reporter_headers: dict[str, str]
) -> None:
    reporter_id = client.get("/auth/me", headers=reporter_headers).json()["id"]
    response = client.patch(
        f"/bugs/{bug_id}/assign", json={"assigned_to": reporter_id}, headers=reporter_headers
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Admin access required"}


def test_assign_missing_user(client: TestClient, bug_id: int, admin_headers: dict[str, str]) -> None:
    response = client.patch(
        f"/bugs/{bug_id}/assign", json={"assigned_to": 404}, headers=admin_headers
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Assignee not found"}


def test_creation_and_priority_history(
    client: TestClient, bug_id: int, reporter_headers: dict[str, str]
) -> None:
    bug_url = f"/bugs/{bug_id}"
    changed = client.put(bug_url, json=EDITED_BUG, headers=reporter_headers)
    assert changed.status_code == 200
    same_priority = {**EDITED_BUG, "title": "A newer title"}
    assert client.put(bug_url, json=same_priority, headers=reporter_headers).status_code == 200

    response = client.get(f"{bug_url}/history", headers=reporter_headers)

    assert response.status_code == 200
    history = response.json()
    assert [(event["action"], event["old_value"], event["new_value"]) for event in history] == [
        ("CREATED", None, "OPEN"),
        ("PRIORITY_CHANGED", "HIGH", "LOW"),
    ]
    assert all(event["changed_by"] == changed.json()["reported_by"] for event in history)
