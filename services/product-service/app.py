"""Product catalogue and stock. Owns the `products` table."""
import os

from flask import Flask, abort, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics
from sqlalchemy import create_engine, text
from werkzeug.exceptions import HTTPException

app = Flask(__name__)
PrometheusMetrics(app, group_by="url_rule", excluded_paths=["/healthz", "/readyz"])
engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)

MAX_INT = 2**31 - 1


@app.errorhandler(HTTPException)
def json_error(err):
    return jsonify(error=err.description), err.code


def positive_int(value, field):
    # bool is an int subclass, so JSON `true` would otherwise pass as 1.
    if type(value) is not int or not 0 < value <= MAX_INT:
        abort(400, f"{field} must be a positive whole number")
    return value


def as_json(row):
    return {"id": row.id, "name": row.name, "price": float(row.price), "stock": row.stock}


@app.get("/healthz")
def healthz():
    return "ok"


@app.get("/readyz")
def readyz():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return "ok"


@app.get("/products")
def list_products():
    # shortcut: newest 50 only, add paging when the catalogue outgrows one page.
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM products ORDER BY id DESC LIMIT 50")).all()
    return jsonify([as_json(r) for r in rows])


@app.post("/products")
def create_product():
    data = request.get_json()
    if not isinstance(data, dict):
        abort(400, "expected a JSON object")
    name, price = data.get("name"), data.get("price")
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 100:
        abort(400, "name must be 1 to 100 characters")
    if type(price) not in (int, float) or not 0 <= price < 10**8:
        abort(400, "price must be a number from 0 to 99999999")
    stock = positive_int(data.get("stock"), "stock")
    with engine.begin() as conn:
        row = conn.execute(
            text("INSERT INTO products (name, price, stock) VALUES (:n, :p, :s) RETURNING *"),
            {"n": name.strip(), "p": round(price, 2), "s": stock},
        ).one()
    return jsonify(as_json(row)), 201


@app.post("/products/<int:product_id>/reserve")
def reserve(product_id):
    qty = positive_int((request.get_json() or {}).get("quantity"), "quantity")
    with engine.begin() as conn:
        # The stock check is inside the UPDATE so two orders cannot take the same last item.
        row = conn.execute(
            text(
                "UPDATE products SET stock = stock - :q "
                "WHERE id = :id AND stock >= :q RETURNING *"
            ),
            {"q": qty, "id": product_id},
        ).one_or_none()
        if row is None:
            found = conn.execute(
                text("SELECT stock FROM products WHERE id = :id"), {"id": product_id}
            ).one_or_none()
            if found is None:
                abort(404, "product not found")
            abort(409, f"only {found.stock} left in stock")
    return jsonify(as_json(row))


@app.post("/products/<int:product_id>/release")
def release(product_id):
    qty = positive_int((request.get_json() or {}).get("quantity"), "quantity")
    with engine.begin() as conn:
        done = conn.execute(
            text("UPDATE products SET stock = stock + :q WHERE id = :id"),
            {"q": qty, "id": product_id},
        ).rowcount
    if not done:
        abort(404, "product not found")
    return "", 204
