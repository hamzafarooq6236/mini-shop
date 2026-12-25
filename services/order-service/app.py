"""Orders. Owns the `orders` table and reserves stock through product-service."""
import os

import requests
from flask import Flask, abort, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics
from sqlalchemy import create_engine, text
from werkzeug.exceptions import HTTPException

app = Flask(__name__)
PrometheusMetrics(app, group_by="url_rule", excluded_paths=["/healthz", "/readyz"])
engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)

PRODUCT_URL = os.environ["PRODUCT_URL"]
TIMEOUT = 5
MAX_INT = 2**31 - 1


@app.errorhandler(HTTPException)
def json_error(err):
    return jsonify(error=err.description), err.code


@app.get("/healthz")
def healthz():
    return "ok"


@app.get("/readyz")
def readyz():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return "ok"


@app.get("/orders")
def list_orders():
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM orders ORDER BY id DESC LIMIT 20")).all()
    return jsonify(
        [
            {
                "id": r.id,
                "product_id": r.product_id,
                "product_name": r.product_name,
                "quantity": r.quantity,
                "total": float(r.total),
            }
            for r in rows
        ]
    )


@app.post("/orders")
def create_order():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400, "expected a JSON object")
    product_id, qty = data.get("product_id"), data.get("quantity")
    for field, value in (("product_id", product_id), ("quantity", qty)):
        if type(value) is not int or not 0 < value <= MAX_INT:
            abort(400, f"{field} must be a positive whole number")

    item = f"{PRODUCT_URL}/products/{product_id}"
    try:
        # shortcut: a timeout after product-service commits leaves stock reserved,
        # add an idempotency key when real money is involved.
        res = requests.post(f"{item}/reserve", json={"quantity": qty}, timeout=TIMEOUT)
    except requests.RequestException:
        abort(503, "product service is unavailable")
    if res.status_code in (404, 409):
        abort(res.status_code, res.json()["error"])
    if not res.ok:
        abort(502, "product service failed")
    product = res.json()

    try:
        with engine.begin() as conn:
            row = conn.execute(
                text(
                    "INSERT INTO orders (product_id, product_name, quantity, total) "
                    "VALUES (:pid, :name, :qty, :total) RETURNING id, total"
                ),
                {
                    "pid": product_id,
                    "name": product["name"],
                    "qty": qty,
                    "total": round(product["price"] * qty, 2),
                },
            ).one()
    except Exception:
        # The order was not saved, so give the reserved stock back.
        requests.post(f"{item}/release", json={"quantity": qty}, timeout=TIMEOUT)
        raise
    return jsonify(id=row.id, total=float(row.total)), 201
