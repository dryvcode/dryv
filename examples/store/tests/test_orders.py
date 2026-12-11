"""Placing orders atomically, and shipping them."""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from conftest import ADA, GRACE, STAFF
from fastapi.testclient import TestClient

from app.database import demo_id

CHECKOUT = "/shop/orders/checkout"


def order(*lines: tuple[str, int]) -> dict[str, object]:
    return {"lines": [{"productId": demo_id(sku), "quantity": n} for sku, n in lines]}


def dump(path: Path) -> list[str]:
    """The whole database as SQL, to compare before and after."""
    connection = sqlite3.connect(path)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def test_an_order_reserves_stock_and_is_priced_by_the_server(
    client: TestClient, stock: Callable[[str], int]
) -> None:
    response = client.post(
        CHECKOUT, json=order(("mug-ink", 2), ("pen-brass", 1)), headers=ADA
    )
    assert response.status_code == 201
    receipt = response.json()
    assert receipt["totalCents"] == 2 * 1400 + 2400
    assert receipt["status"] == "placed"
    assert receipt["customerName"] == "Ada Lovelace"
    assert len(receipt["lines"]) == 2
    assert stock("mug-ink") == 10
    assert stock("pen-brass") == 7


def test_too_little_stock_changes_nothing(
    client: TestClient, database_path: Path
) -> None:
    before = dump(database_path)
    # The first line could be satisfied; the second cannot.
    response = client.post(
        CHECKOUT, json=order(("mug-ink", 2), ("cap-moss", 2)), headers=ADA
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "OUT_OF_STOCK"
    assert detail["payload"]["productName"] == "Moss Cap"
    assert detail["payload"]["available"] == 1
    assert dump(database_path) == before


def test_an_unknown_product_changes_nothing(
    client: TestClient, database_path: Path
) -> None:
    before = dump(database_path)
    response = client.post(
        CHECKOUT, json=order(("mug-ink", 1), ("nothing", 1)), headers=ADA
    )
    assert response.status_code == 404
    assert dump(database_path) == before


def test_a_product_may_appear_on_one_line_only(client: TestClient) -> None:
    response = client.post(
        CHECKOUT, json=order(("mug-ink", 1), ("mug-ink", 1)), headers=ADA
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "DUPLICATE_LINE"


def test_an_empty_order_is_rejected(client: TestClient) -> None:
    assert client.post(CHECKOUT, json=order(), headers=ADA).status_code == 422


def test_customers_see_only_their_own_orders(client: TestClient) -> None:
    client.post(CHECKOUT, json=order(("mug-ink", 1)), headers=ADA)
    assert len(client.get("/shop/orders/mine", headers=ADA).json()) == 1
    assert client.get("/shop/orders/mine", headers=GRACE).json() == []


def test_staff_ship_an_order_once(client: TestClient) -> None:
    placed = client.post(CHECKOUT, json=order(("mug-ink", 1)), headers=ADA).json()
    assert [
        o["id"] for o in client.get("/office/orders/queue", headers=STAFF).json()
    ] == [placed["id"]]
    url = f"/office/orders/{placed['id']}/ship"
    shipped = client.post(url, headers=STAFF)
    assert shipped.status_code == 200
    assert shipped.json()["status"] == "shipped"
    assert client.get("/shop/orders/mine", headers=ADA).json()[0]["status"] == "shipped"
    again = client.post(url, headers=STAFF)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "ALREADY_SHIPPED"


def test_shipping_an_unknown_order_fails(client: TestClient) -> None:
    response = client.post(f"/office/orders/{demo_id('nothing')}/ship", headers=STAFF)
    assert response.status_code == 404
