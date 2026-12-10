"""Browsing, filtering, paging and adding products."""

from conftest import STAFF
from fastapi.testclient import TestClient

from app.database import PRODUCTS, demo_id

PRODUCTS_URL = "/shop/catalog/products"

NEW = {
    "sku": "mug-red",
    "name": "Red Mug",
    "description": "A red one.",
    "category": "kitchen",
    "priceCents": 1000,
    "listPriceCents": 1200,
    "stock": 4,
}


def test_the_catalogue_is_paginated(client: TestClient) -> None:
    first = client.get(PRODUCTS_URL).json()
    second = client.get(PRODUCTS_URL, params={"page": 2}).json()
    assert first["total"] == second["total"] == len(PRODUCTS)
    assert len(first["items"]) == 6
    assert len(second["items"]) == len(PRODUCTS) - 6
    assert not {p["id"] for p in first["items"]} & {p["id"] for p in second["items"]}


def test_filters_combine(client: TestClient) -> None:
    query = {"category": "kitchen", "inStockOnly": True, "search": "mug"}
    found = client.get(PRODUCTS_URL, params=query).json()
    assert sorted(p["sku"] for p in found["items"]) == ["mug-ink", "mug-sand"]
    everything = client.get(PRODUCTS_URL, params={"category": "kitchen"}).json()
    in_stock = client.get(
        PRODUCTS_URL, params={"category": "kitchen", "inStockOnly": True}
    ).json()
    assert everything["total"] == in_stock["total"] + 1


def test_search_text_is_not_a_pattern_or_sql(client: TestClient) -> None:
    for search in ["%", "_", "' OR 1=1 --"]:
        assert client.get(PRODUCTS_URL, params={"search": search}).json()["total"] == 0


def test_the_generated_rules_reject_bad_queries(client: TestClient) -> None:
    for query in [{"pageSize": 1000}, {"page": 0}, {"category": "cars"}]:
        assert client.get(PRODUCTS_URL, params=query).status_code == 422


def test_an_unknown_product_is_a_declared_failure(client: TestClient) -> None:
    response = client.get(f"{PRODUCTS_URL}/{demo_id('nothing')}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PRODUCT_NOT_FOUND"


def test_staff_add_a_product_once(client: TestClient) -> None:
    url = "/office/catalog/products"
    created = client.post(url, json=NEW, headers=STAFF)
    assert created.status_code == 201
    assert client.get(f"{PRODUCTS_URL}/{created.json()['id']}").json()["stock"] == 4
    again = client.post(url, json=NEW, headers=STAFF)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "DUPLICATE_SKU"


def test_the_price_invariant_is_enforced(client: TestClient) -> None:
    body = {**NEW, "priceCents": 2000}
    response = client.post("/office/catalog/products", json=body, headers=STAFF)
    assert response.status_code == 422
    assert "above the list price" in response.text
