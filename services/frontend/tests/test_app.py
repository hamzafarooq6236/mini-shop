import os
from unittest.mock import Mock

import pytest
import requests

os.environ["SECRET_KEY"] = "test"
os.environ["PRODUCT_URL"] = "http://products"
os.environ["ORDER_URL"] = "http://orders"
os.environ["APP_VERSION"] = "9.9"

from app import app  # noqa: E402

DATA = {
    "http://products/products": [{"id": 1, "name": "<b>Mouse</b>", "price": 24.5, "stock": 8}],
    "http://orders/orders": [{"id": 5, "product_name": "Hub", "quantity": 2, "total": 78}],
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda url, timeout: Mock(json=lambda: DATA[url]))
    return app.test_client()


@pytest.fixture
def post(monkeypatch):
    post = Mock(return_value=Mock(ok=True))
    monkeypatch.setattr(requests, "post", post)
    return post


def test_index_shows_products_orders_and_version(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "$24.50" in res.text and "$78.00" in res.text and "9.9" in res.text


def test_product_names_are_escaped(client):
    assert "<b>Mouse</b>" not in client.get("/").text


def test_page_still_renders_when_a_service_is_down(client, monkeypatch):
    monkeypatch.setattr(requests, "get", Mock(side_effect=requests.ConnectionError))
    res = client.get("/")
    assert res.status_code == 503
    assert "Products are unavailable" in res.text


def test_order_is_sent_to_order_service(client, post):
    res = client.post("/orders", data={"product_id": "1", "quantity": "2"}, follow_redirects=True)
    assert "Order placed" in res.text
    assert post.call_args.args[0] == "http://orders/orders"
    assert post.call_args.kwargs["json"] == {"product_id": 1, "quantity": 2}


def test_product_is_sent_to_product_service(client, post):
    form = {"name": "Desk", "price": "99.5", "stock": "4"}
    assert "Added Desk" in client.post("/products", data=form, follow_redirects=True).text
    assert post.call_args.args[0] == "http://products/products"
    assert post.call_args.kwargs["json"] == {"name": "Desk", "price": 99.5, "stock": 4}


def test_service_error_is_shown(client, post):
    post.return_value = Mock(ok=False, json=lambda: {"error": "only 3 left in stock"})
    res = client.post("/orders", data={"product_id": "1", "quantity": "9"}, follow_redirects=True)
    assert "only 3 left in stock" in res.text


def test_non_numeric_quantity(client, post):
    res = client.post("/orders", data={"product_id": "1", "quantity": "x"}, follow_redirects=True)
    assert "must be a whole number" in res.text
    post.assert_not_called()


def test_service_down_on_submit(client, post):
    post.side_effect = requests.Timeout
    res = client.post("/orders", data={"product_id": "1", "quantity": "1"}, follow_redirects=True)
    assert "unavailable" in res.text


def test_health_and_metrics(client):
    client.get("/")
    assert client.get("/healthz").status_code == 200
    assert b"flask_http_request_duration_seconds_bucket" in client.get("/metrics").data
