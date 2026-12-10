"""The generated routes, called over HTTP."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import BOOK_ID, WRITER_ID, Books

USER = {"X-User": "reader"}
LIBRARIAN = {"X-User": "librarian"}
NEW_BOOK = {
    "writerId": WRITER_ID,
    "code": "bk-12-x",
    "title": "Dune",
    "price": 5,
    "listPrice": 10,
}


@pytest.fixture
def books() -> Books:
    return Books()


@pytest.fixture
def client(books: Books) -> TestClient:
    return TestClient(create_app(books))


def create(client: TestClient) -> None:
    response = client.post("/library/books", json=NEW_BOOK, headers=USER)
    assert response.status_code == 201, response.text


def test_body_input_and_defaults(client: TestClient) -> None:
    response = client.post("/library/books", json=NEW_BOOK, headers=USER)
    assert response.status_code == 201, response.text
    assert response.json() == {
        **NEW_BOOK,
        "id": BOOK_ID,
        "genre": "fiction",
        "pages": 100,
        "inStock": True,
        "archived": False,
        "motto": 'He said "hi" \\ it\'s fine',
        "subtitle": None,
    }


def test_unknown_fields_are_rejected(client: TestClient) -> None:
    response = client.post(
        "/library/books", json={**NEW_BOOK, "extra": 1}, headers=USER
    )
    assert response.status_code == 422


def test_invariant_is_checked(client: TestClient) -> None:
    response = client.post(
        "/library/books", json={**NEW_BOOK, "price": 11}, headers=USER
    )
    assert response.status_code == 422
    assert "price exceeds list price" in response.text


def test_declared_failures(client: TestClient) -> None:
    missing = client.get(f"/library/books/{BOOK_ID}")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "BOOK_NOT_FOUND"
    create(client)
    again = client.post("/library/books", json=NEW_BOOK, headers=USER)
    assert again.status_code == 409
    detail = again.json()["detail"]
    assert (detail["code"], detail["message"]) == (
        "DUPLICATE_CODE",
        "that code is taken",
    )
    assert detail["payload"]["code"] == NEW_BOOK["code"]


def test_path_parameter(client: TestClient) -> None:
    create(client)
    assert client.get(f"/library/books/{BOOK_ID}").json()["title"] == "Dune"
    assert client.get("/library/books/not-a-uuid").status_code == 422


def test_query_header_and_cookie_parameters(client: TestClient, books: Books) -> None:
    create(client)
    client.cookies.set("session", "s1")
    response = client.get(
        "/library/search", params={"q": "Du", "limit": 5}, headers={"X-Trace-Id": "t1"}
    )
    assert response.status_code == 200, response.text
    assert [book["title"] for book in response.json()] == ["Dune"]
    assert books.last_search == ("Du", 5, "t1", "s1")
    assert (
        client.get("/library/search", params={"q": "Du", "limit": 5}).status_code == 422
    )


def test_query_object(client: TestClient, books: Books) -> None:
    create(client)
    response = client.get("/library/books", params={"genre": "history", "maxPages": 50})
    assert response.status_code == 200, response.text
    assert response.json() == []
    assert books.last_filter is not None
    assert (books.last_filter.genre, books.last_filter.max_pages) == ("history", 50)
    assert len(client.get("/library/books").json()) == 1
    assert client.get("/library/books", params={"other": "1"}).status_code == 422


def test_embedded_body_field(client: TestClient) -> None:
    create(client)
    response = client.patch(
        f"/library/books/{BOOK_ID}", json={"title": "Emma"}, headers=LIBRARIAN
    )
    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Emma"


def test_authentication_and_policy(client: TestClient, books: Books) -> None:
    assert client.post("/library/books", json=NEW_BOOK).status_code == 401
    # Access is refused even when the body is invalid.
    assert client.post("/library/books", json={}).status_code == 401
    assert books.books == {}
    create(client)
    url = f"/library/books/{BOOK_ID}"
    assert client.delete(url).status_code == 401
    assert client.delete(url, headers=USER).status_code == 403
    assert client.patch(url, json={"title": "No"}, headers=USER).status_code == 403
    assert BOOK_ID in books.books
    deleted = client.delete(url, headers=LIBRARIAN)
    assert (deleted.status_code, deleted.content) == (204, b"")
    assert books.books == {}


@pytest.mark.parametrize(
    "body",
    [
        {"requiredValue": "a", "requiredNullable": "b"},
        {"requiredValue": "a", "requiredNullable": None},
        {"requiredValue": "a", "requiredNullable": "b", "optionalValue": "c"},
        {"requiredValue": "a", "requiredNullable": "b", "optionalNullable": None},
        {"requiredValue": "a", "requiredNullable": "b", "optionalNullable": "d"},
    ],
)
def test_presence_round_trips(client: TestClient, body: dict[str, str | None]) -> None:
    response = client.post("/library/presence", json=body)
    assert response.status_code == 200, response.text
    assert response.json() == body


def test_openapi(client: TestClient) -> None:
    document = client.get("/openapi.json").json()
    paths = document["paths"]
    assert set(paths["/library/books/{id}"]["get"]["responses"]) == {
        "200",
        "404",
        "422",
    }
    assert {"201", "401", "403", "409"} <= set(
        paths["/library/books"]["post"]["responses"]
    )
    schemas = document["components"]["schemas"]
    presence = next(
        value for key, value in schemas.items() if key.startswith("Presence")
    )
    assert set(presence["required"]) == {"requiredValue", "requiredNullable"}
