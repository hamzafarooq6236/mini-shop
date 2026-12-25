-- One database server; each service reads and writes only its own table.
CREATE TABLE products (
    id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name  TEXT           NOT NULL,
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    stock INTEGER        NOT NULL CHECK (stock >= 0)
);

CREATE TABLE orders (
    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id   INTEGER        NOT NULL,
    product_name TEXT           NOT NULL,
    quantity     INTEGER        NOT NULL CHECK (quantity > 0),
    total        NUMERIC(12, 2) NOT NULL,
    created_at   TIMESTAMPTZ    NOT NULL DEFAULT now()
);

INSERT INTO products (name, price, stock) VALUES
    ('Mechanical Keyboard', 89.99, 100000),
    ('Wireless Mouse',      24.50, 100000),
    ('USB-C Hub',           39.00, 100000),
    ('Laptop Stand',        45.25, 5);
