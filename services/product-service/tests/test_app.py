import os

import pytest

os.environ["DATABASE_URL"] = "sqlite://"

from sqlalchemy import text  # noqa: E402

from app import app, engine  # noqa: E402


@pytest.fixture
def client():
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS products"))
        conn.execute(
            text("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price NUMERIC, stock INTEGER)")
        )
        conn.execute(text("INSERT INTO products VALUES (1, 'Mouse', 24.5, 3)"))
    return app.test_client()


def stock(client):
    return client.get("/products").json[0]["stock"]


def test_list_products(client):
    assert client.get("/products").json == [{"id": 1, "name": "Mouse", "price": 24.5, "stock": 3}]


def test_create_product(client):
    res = client.post("/products", json={"name": " Desk ", "price": 120, "stock": 7})
    assert res.status_code == 201
    assert res.json == {"id": 2, "name": "Desk", "price": 120.0, "stock": 7}


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "", "price": 1, "stock": 1},
        {"name": "x" * 101, "price": 1, "stock": 1},
        {"name": "x", "price": -1, "stock": 1},
        {"name": "x", "price": "1", "stock": 1},
        {"name": "x", "price": float("nan"), "stock": 1},
        {"name": "x", "price": 1, "stock": 0},
        {"name": "x", "price": 1, "stock": True},
        {},
        [],
    ],
)
def test_create_rejects_bad_input(client, bad):
    assert client.post("/products", json=bad).status_code == 400


def test_reserve_takes_stock(client):
    res = client.post("/products/1/reserve", json={"quantity": 2})
    assert res.status_code == 200
    assert stock(client) == 1


def test_reserve_more_than_stock_changes_nothing(client):
    res = client.post("/products/1/reserve", json={"quantity": 4})
    assert res.status_code == 409
    assert res.json["error"] == "only 3 left in stock"
    assert stock(client) == 3


def test_reserve_unknown_product(client):
    assert client.post("/products/99/reserve", json={"quantity": 1}).status_code == 404


@pytest.mark.parametrize("qty", [0, -1, "1", 1.5, None])
def test_reserve_rejects_bad_quantity(client, qty):
    assert client.post("/products/1/reserve", json={"quantity": qty}).status_code == 400


def test_release_returns_stock(client):
    assert client.post("/products/1/release", json={"quantity": 2}).status_code == 204
    assert stock(client) == 5


def test_health_ready_and_metrics(client):
    client.get("/products")
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    assert b"flask_http_request_duration_seconds_bucket" in client.get("/metrics").data
