import os
from unittest.mock import Mock

import pytest
import requests

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["PRODUCT_URL"] = "http://product-service"

from sqlalchemy import text  # noqa: E402

import app as order_app  # noqa: E402

MOUSE = {"id": 1, "name": "Mouse", "price": 24.5, "stock": 8}


def reply(status, body):
    return Mock(status_code=status, ok=status < 400, json=lambda: body)


@pytest.fixture
def client():
    with order_app.engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS orders"))
        conn.execute(
            text(
                "CREATE TABLE orders (id INTEGER PRIMARY KEY, product_id INTEGER, "
                "product_name TEXT, quantity INTEGER, total NUMERIC)"
            )
        )
    return order_app.app.test_client()


@pytest.fixture
def product_service(monkeypatch):
    post = Mock(return_value=reply(200, MOUSE))
    monkeypatch.setattr(requests, "post", post)
    return post


def test_order_reserves_stock_and_is_saved(client, product_service):
    res = client.post("/orders", json={"product_id": 1, "quantity": 2})
    assert res.status_code == 201
    assert res.json == {"id": 1, "total": 49.0}
    url = product_service.call_args.args[0]
    assert url == "http://product-service/products/1/reserve"
    assert client.get("/orders").json == [
        {"id": 1, "product_id": 1, "product_name": "Mouse", "quantity": 2, "total": 49.0}
    ]


@pytest.mark.parametrize("status", [404, 409])
def test_refused_reservation_saves_no_order(client, product_service, status):
    product_service.return_value = reply(status, {"error": "no"})
    res = client.post("/orders", json={"product_id": 1, "quantity": 2})
    assert (res.status_code, res.json) == (status, {"error": "no"})
    assert client.get("/orders").json == []


def test_product_service_down(client, product_service):
    product_service.side_effect = requests.ConnectionError
    assert client.post("/orders", json={"product_id": 1, "quantity": 1}).status_code == 503


def test_product_service_error(client, product_service):
    product_service.return_value = reply(500, {})
    assert client.post("/orders", json={"product_id": 1, "quantity": 1}).status_code == 502


def test_failed_save_gives_stock_back(client, product_service):
    with order_app.engine.begin() as conn:
        conn.execute(text("DROP TABLE orders"))
    assert client.post("/orders", json={"product_id": 1, "quantity": 2}).status_code == 500
    assert product_service.call_args.args[0].endswith("/products/1/release")
    assert product_service.call_args.kwargs["json"] == {"quantity": 2}


@pytest.mark.parametrize(
    "bad",
    [{}, [], {"product_id": 1}, {"product_id": "1", "quantity": 1}, {"product_id": 1, "quantity": 0}],
)
def test_rejects_bad_input(client, product_service, bad):
    assert client.post("/orders", json=bad).status_code == 400
    product_service.assert_not_called()


def test_health_ready_and_metrics(client):
    client.get("/orders")
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    assert b"flask_http_request_duration_seconds_bucket" in client.get("/metrics").data
