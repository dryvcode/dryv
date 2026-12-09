from uuid import uuid4

from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def payload() -> dict[str, object]:
    return {"external_customer_id": str(uuid4()), "display_name": "Ada Lovelace"}


def test_create_get_and_list_users() -> None:
    created = client.post("/users", json=payload())
    assert created.status_code == 201
    user = created.json()
    assert user["status"] == "active"

    detail = client.get(f"/users/{user['id']}").json()
    assert detail["id"] == user["id"]
    assert detail["external_customer_id"] == user["external_customer_id"]
    assert "opaque_payload" not in detail
    assert "runtime_metadata" not in detail
    listed = client.get("/users").json()
    assert any(item["id"] == user["id"] for item in listed["items"])
    assert listed["total"] >= 1
    filtered = client.get("/users", params={"display_name": "Nobody"}).json()
    assert filtered == {"items": [], "total": 0}


def test_generated_models_validate_requests() -> None:
    assert (
        client.post("/users", json={**payload(), "display_name": ""}).status_code == 422
    )
    assert (
        client.post("/users", json={**payload(), "id": str(uuid4())}).status_code == 422
    )


def test_update_user_applies_only_the_edit_projection() -> None:
    created = client.post("/users", json=payload())
    assert created.status_code == 201
    user = created.json()

    updated = client.patch(f"/users/{user['id']}", json={"display_name": "Ada Byron"})
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "Ada Byron"
    assert updated.json()["id"] == user["id"]
    assert updated.json()["external_customer_id"] == user["external_customer_id"]

    excluded = client.patch(
        f"/users/{user['id']}", json={"external_customer_id": str(uuid4())}
    )
    assert excluded.status_code == 422
    assert (
        client.patch(f"/users/{uuid4()}", json={"display_name": "Grace"}).status_code
        == 404
    )


def test_handwritten_failures_surface_as_http_errors() -> None:
    assert client.get(f"/users/{uuid4()}").status_code == 404
    first = payload()
    assert client.post("/users", json=first).status_code == 201
    assert client.post("/users", json=first).status_code == 409
