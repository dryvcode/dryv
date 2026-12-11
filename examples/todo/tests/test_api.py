"""Every operation over HTTP, against a temporary SQLite file."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

MISSING = "00000000-0000-4000-8000-000000000000"


@pytest.fixture
def database(tmp_path: Path) -> Path:
    return tmp_path / "todo.db"


@pytest.fixture
def client(database: Path) -> Iterator[TestClient]:
    with TestClient(create_app(database)) as client:
        yield client


def new_project(client: TestClient, name: str = "Home") -> str:
    response = client.post("/api/projects", json={"name": name})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def new_task(client: TestClient, project: str, **fields: object) -> dict[str, object]:
    body = {"projectId": project, "title": "Water the plants", **fields}
    response = client.post("/api/tasks", json=body)
    assert response.status_code == 201, response.text
    task: dict[str, object] = response.json()
    return task


def titles(client: TestClient, project: str, **query: str) -> list[str]:
    response = client.get("/api/tasks", params={"projectId": project, **query})
    assert response.status_code == 200, response.text
    return [task["title"] for task in response.json()]


def test_create_and_list_projects(client: TestClient) -> None:
    assert client.get("/api/projects").json() == []
    new_project(client, "work")
    new_project(client, "Home")
    assert [p["name"] for p in client.get("/api/projects").json()] == ["Home", "work"]


def test_create_task_applies_defaults(client: TestClient) -> None:
    task = new_task(client, new_project(client))
    assert task["status"] == "open"
    assert task["priority"] == "medium"
    # Nullable fields are present in responses even when they were never sent.
    assert task["startOn"] is None
    assert task["dueOn"] is None


def test_list_filters_by_status(client: TestClient) -> None:
    project = new_project(client)
    done = new_task(client, project, title="Done one")
    new_task(client, project, title="Open one")
    client.patch(f"/api/tasks/{done['id']}", json={"changes": {"status": "done"}})
    assert titles(client, project) == ["Open one", "Done one"]
    assert titles(client, project, status="open") == ["Open one"]
    assert titles(client, project, status="done") == ["Done one"]


def test_update_changes_only_what_was_sent(client: TestClient) -> None:
    task = new_task(client, new_project(client), priority="high", dueOn="2027-03-01")
    url = f"/api/tasks/{task['id']}"
    updated = client.patch(url, json={"changes": {"status": "done"}}).json()
    assert updated == {**task, "status": "done"}
    # An explicit null clears a nullable field.
    cleared = client.patch(url, json={"changes": {"dueOn": None}}).json()
    assert cleared["dueOn"] is None
    assert cleared["priority"] == "high"


def test_delete_task(client: TestClient) -> None:
    project = new_project(client)
    task = new_task(client, project)
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert titles(client, project) == []


def test_unknown_ids_answer_the_declared_failure(client: TestClient) -> None:
    responses = [
        client.get("/api/tasks", params={"projectId": MISSING}),
        client.post("/api/tasks", json={"projectId": MISSING, "title": "x"}),
        client.patch(f"/api/tasks/{MISSING}", json={"changes": {}}),
        client.delete(f"/api/tasks/{MISSING}"),
    ]
    for response in responses:
        assert response.status_code == 404, response.text
        assert response.json()["detail"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    "fields",
    [
        {"title": ""},
        {"title": "x" * 121},
        {"priority": "urgent"},
        # Optional is not nullable: priority may be left out, but not null.
        {"priority": None},
        {"dueOn": "tomorrow"},
        {"startOn": "2027-02-02", "dueOn": "2027-02-01"},
        # The server assigns these, and unknown fields are refused.
        {"status": "done"},
        {"id": MISSING},
    ],
)
def test_invalid_tasks_are_refused(
    client: TestClient, fields: dict[str, object]
) -> None:
    project = new_project(client)
    body = {"projectId": project, "title": "ok", **fields}
    assert client.post("/api/tasks", json=body).status_code == 422
    assert titles(client, project) == []


def test_invalid_project_is_refused(client: TestClient) -> None:
    assert client.post("/api/projects", json={"name": ""}).status_code == 422


def test_date_rule_covers_stored_dates(client: TestClient) -> None:
    task = new_task(client, new_project(client), startOn="2027-05-10")
    url = f"/api/tasks/{task['id']}"
    response = client.patch(url, json={"changes": {"dueOn": "2027-05-01"}})
    assert response.status_code == 422, response.text


def test_data_survives_a_restart(database: Path) -> None:
    with TestClient(create_app(database)) as first:
        project = new_project(first)
        new_task(first, project, title="Still here")
    with TestClient(create_app(database)) as second:
        assert titles(second, project) == ["Still here"]


def test_page_and_api_documentation_are_served(client: TestClient) -> None:
    assert "<title>Todo" in client.get("/").text
    assert client.get("/main.js").status_code == 200
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {"/api/projects", "/api/tasks", "/api/tasks/{id}"}
