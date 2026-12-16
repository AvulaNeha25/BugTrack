import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def view_bugs(
    client: TestClient, reporter_headers: dict[str, str], admin_headers: dict[str, str]
) -> dict[str, dict]:
    bugs = {}
    for key, title, priority, headers in [
        ("first", "Export fails at 50% progress", "HIGH", reporter_headers),
        ("second", "Export displays the wrong columns", "MEDIUM", admin_headers),
        ("third", "Report layout shifts", "LOW", reporter_headers),
        ("deleted", "Export hangs", "CRITICAL", reporter_headers),
    ]:
        response = client.post(
            "/bugs",
            headers=headers,
            json={"title": title, "priority": priority, "description": "Steps to reproduce Export."},
        )
        assert response.status_code == 201
        bugs[key] = response.json()

    first_id = bugs["first"]["id"]
    admin_id = bugs["second"]["reported_by"]
    status = client.patch(
        f"/bugs/{first_id}/status", headers=reporter_headers, json={"status": "IN_PROGRESS"}
    )
    assert status.status_code == 200
    assignment = client.patch(
        f"/bugs/{first_id}/assign", headers=admin_headers, json={"assigned_to": admin_id}
    )
    assert assignment.status_code == 200
    assert client.delete(f"/bugs/{bugs['deleted']['id']}", headers=admin_headers).status_code == 204
    return bugs


@pytest.mark.parametrize(
    ("key", "value", "matches"),
    [
        ("status", "IN_PROGRESS", ["first"]),
        ("priority", "MEDIUM", ["second"]),
        ("assigned_to", "admin_id", ["first"]),
        ("reported_by", "reporter_id", ["third", "first"]),
        ("search", " eXpOrT ", ["second", "first"]),
        ("search", "%", ["first"]),
        ("priority", "CRITICAL", []),
    ],
)
def test_bug_filters(
    client: TestClient,
    reporter_headers: dict[str, str],
    view_bugs: dict[str, dict],
    key: str,
    value: str,
    matches: list[str],
) -> None:
    ids = {
        "admin_id": view_bugs["second"]["reported_by"],
        "reporter_id": view_bugs["first"]["reported_by"],
    }
    response = client.get("/bugs", params={key: ids.get(value, value)}, headers=reporter_headers)

    assert response.status_code == 200
    result = response.json()
    assert result["total"] == len(matches)
    assert [item["id"] for item in result["items"]] == [view_bugs[match]["id"] for match in matches]


def test_combined_filters_and_pagination(
    client: TestClient, reporter_headers: dict[str, str], view_bugs: dict[str, dict]
) -> None:
    params = {"search": "export", "page_size": 1}
    for page, expected in [(1, ["second"]), (2, ["first"]), (3, [])]:
        response = client.get("/bugs", params={**params, "page": page}, headers=reporter_headers)
        assert response.status_code == 200
        result = response.json()
        assert result["total"] == 2
        assert result["page"] == page
        assert result["page_size"] == 1
        assert [item["id"] for item in result["items"]] == [
            view_bugs[key]["id"] for key in expected
        ]

    combined = client.get(
        "/bugs",
        params={**params, "status": "IN_PROGRESS", "priority": "HIGH"},
        headers=reporter_headers,
    )
    assert combined.status_code == 200
    assert combined.json()["total"] == 1
    assert combined.json()["items"][0]["id"] == view_bugs["first"]["id"]


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page_size": 101}, {"status": "INVALID"}, {"assigned_to": -1}, {"search": " "}],
)
def test_invalid_list_filters(client: TestClient, reporter_headers: dict[str, str], params: dict) -> None:
    assert client.get("/bugs", params=params, headers=reporter_headers).status_code == 422


def test_comments_on_another_users_bug(
    client: TestClient,
    reporter_headers: dict[str, str],
    admin_headers: dict[str, str],
    view_bugs: dict[str, dict],
) -> None:
    bug = view_bugs["second"]
    url = f"/bugs/{bug['id']}/comments"
    reporter_id = view_bugs["first"]["reported_by"]

    assert client.get(url, headers=reporter_headers).json() == []
    first = client.post(url, headers=reporter_headers, json={"content": "  I reproduced this.  "})
    second = client.post(url, headers=admin_headers, json={"content": "Thanks for checking."})

    assert first.status_code == second.status_code == 201
    assert first.json()["user_id"] == reporter_id
    assert first.json()["bug_id"] == bug["id"]
    assert first.json()["content"] == "I reproduced this."
    assert first.json()["created_at"]
    assert client.get(url, headers=reporter_headers).json() == [first.json(), second.json()]

    assert client.delete(f"/bugs/{bug['id']}", headers=admin_headers).status_code == 204
    assert client.get(url, headers=reporter_headers).status_code == 404
    assert client.post(url, headers=reporter_headers, json={"content": "New comment"}).status_code == 404


def test_comment_validation_and_missing_bug(
    client: TestClient, reporter_headers: dict[str, str], view_bugs: dict[str, dict]
) -> None:
    url = f"/bugs/{view_bugs['first']['id']}/comments"
    assert client.post(url, headers=reporter_headers, json={"content": "  "}).status_code == 422
    assert client.post(url, headers=reporter_headers, json={}).status_code == 422
    assert client.get(url).status_code == 401
    missing = "/bugs/404/comments"
    assert client.get(missing, headers=reporter_headers).status_code == 404
    assert client.post(missing, headers=reporter_headers, json={"content": "Hello"}).status_code == 404


def test_dashboard_summary(
    client: TestClient, reporter_headers: dict[str, str], view_bugs: dict[str, dict]
) -> None:
    response = client.get("/dashboard/summary", headers=reporter_headers)

    assert response.status_code == 200
    assert response.json() == {
        "total": 3,
        "by_status": {"OPEN": 2, "IN_PROGRESS": 1, "RESOLVED": 0, "CLOSED": 0},
        "by_priority": {"LOW": 1, "MEDIUM": 1, "HIGH": 1, "CRITICAL": 0},
    }


def test_empty_dashboard(client: TestClient, reporter_headers: dict[str, str]) -> None:
    assert client.get("/dashboard/summary").status_code == 401
    response = client.get("/dashboard/summary", headers=reporter_headers)

    assert response.status_code == 200
    assert response.json() == {
        "total": 0,
        "by_status": {"OPEN": 0, "IN_PROGRESS": 0, "RESOLVED": 0, "CLOSED": 0},
        "by_priority": {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
    }
