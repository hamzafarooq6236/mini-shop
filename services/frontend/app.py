"""Web UI. Has no database access: it calls product-service and order-service."""
import os

import requests
from flask import Flask, flash, redirect, render_template, request, url_for
from prometheus_flask_exporter import PrometheusMetrics

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
PrometheusMetrics(app, group_by="url_rule", excluded_paths=["/healthz"])

PRODUCT_URL = os.environ["PRODUCT_URL"]
ORDER_URL = os.environ["ORDER_URL"]
VERSION = os.environ.get("APP_VERSION", "dev")
TIMEOUT = 10


def fetch(url):
    """Return (rows, ok) so one broken service does not take the whole page down."""
    try:
        res = requests.get(url, timeout=TIMEOUT)
        res.raise_for_status()
        return res.json(), True
    except requests.RequestException as err:
        app.logger.warning("GET %s failed: %s", url, err)
        return [], False


def submit(url, payload, success):
    try:
        res = requests.post(url, json=payload, timeout=TIMEOUT)
        if res.ok:
            flash(success, "success")
        else:
            flash(res.json()["error"], "error")
    except (requests.RequestException, ValueError, KeyError) as err:
        app.logger.warning("POST %s failed: %s", url, err)
        flash("The service is unavailable, please try again", "error")
    return redirect(url_for("index"))


@app.get("/healthz")
def healthz():
    return "ok"


@app.get("/")
def index():
    products, products_ok = fetch(f"{PRODUCT_URL}/products")
    orders, orders_ok = fetch(f"{ORDER_URL}/orders")
    page = render_template(
        "index.html",
        products=products,
        orders=orders,
        products_ok=products_ok,
        orders_ok=orders_ok,
        version=VERSION,
    )
    # A failed dependency must be visible to probes, load tests and Prometheus.
    return page, 200 if products_ok and orders_ok else 503


@app.post("/products")
def add_product():
    form = request.form
    try:
        payload = {
            "name": form["name"],
            "price": float(form["price"]),
            "stock": int(form["stock"]),
        }
    except ValueError:
        flash("Price and stock must be numbers", "error")
        return redirect(url_for("index"))
    return submit(f"{PRODUCT_URL}/products", payload, f"Added {payload['name']}")


@app.post("/orders")
def place_order():
    try:
        payload = {
            "product_id": int(request.form["product_id"]),
            "quantity": int(request.form["quantity"]),
        }
    except ValueError:
        flash("Quantity must be a whole number", "error")
        return redirect(url_for("index"))
    return submit(f"{ORDER_URL}/orders", payload, "Order placed")
