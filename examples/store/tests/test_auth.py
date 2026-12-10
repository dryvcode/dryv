"""Anonymous and wrong-role callers are refused on every protected route."""

from pathlib import Path

import pytest
from conftest import ADA, STAFF
from fastapi.testclient import TestClient

from app.database import demo_id
from app.main import create_app

# method, path, and a caller with the wrong role (None when any role will do).
PROTECTED = [
    ("GET", "/shop/customers/me", None),
    ("GET", "/shop/orders/mine", STAFF),
    ("POST", "/shop/orders/checkout", STAFF),
    ("GET", "/office/orders/queue", ADA),
    ("POST", f"/office/orders/{demo_id('any')}/ship", ADA),
    ("POST", "/office/catalog/products", ADA),
]


@pytest.mark.parametrize(("method", "path", "_wrong"), PROTECTED)
def test_anonymous_callers_get_401(
    client: TestClient, method: str, path: str, _wrong: object
) -> None:
    assert client.request(method, path).status_code == 401
    forged = {"Authorization": "Bearer made-up"}
    assert client.request(method, path, headers=forged).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "wrong"), [row for row in PROTECTED if row[2]]
)
def test_the_wrong_role_gets_403(
    client: TestClient, method: str, path: str, wrong: dict[str, str]
) -> None:
    assert client.request(method, path, headers=wrong).status_code == 403


def test_the_profile_projection_hides_the_staff_note(client: TestClient) -> None:
    profile = client.get("/shop/customers/me", headers=ADA).json()
    assert sorted(profile) == ["email", "id", "name", "role"]
    assert profile["name"] == "Ada Lovelace"


def test_every_route_of_the_contract_is_covered(database_path: Path) -> None:
    """A new protected route must be added to the list above."""
    paths = create_app(database_path).openapi()["paths"]
    protected = {
        (method.upper(), path)
        for path, methods in paths.items()
        for method, operation in methods.items()
        if "401" in operation["responses"]
    }
    listed = {
        (method, path.replace(demo_id("any"), "{id}")) for method, path, _ in PROTECTED
    }
    assert protected == listed
