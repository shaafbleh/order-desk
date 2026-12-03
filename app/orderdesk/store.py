"""SQLite storage for Order Desk: schema, connection and the money rules."""
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS products (
    id               INTEGER PRIMARY KEY,
    sku              TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    unit_price_pence INTEGER NOT NULL CHECK (unit_price_pence > 0)
);
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY,
    customer_id     INTEGER NOT NULL REFERENCES customers(id),
    status          TEXT NOT NULL DEFAULT 'new'
                    CHECK (status IN ('new', 'paid', 'shipped', 'cancelled')),
    subtotal_pence  INTEGER NOT NULL,
    vat_pence       INTEGER NOT NULL,
    total_pence     INTEGER NOT NULL,
    idempotency_key TEXT UNIQUE,
    request_hash    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS order_lines (
    id               INTEGER PRIMARY KEY,
    order_id         INTEGER NOT NULL REFERENCES orders(id),
    product_id       INTEGER NOT NULL REFERENCES products(id),
    quantity         INTEGER NOT NULL,
    unit_price_pence INTEGER NOT NULL,
    line_total_pence INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS order_lines_order ON order_lines(order_id);
"""

VAT_PERCENT = 20


def connect(db_path):
    conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


class Store:
    """One connection, one lock: requests are served one at a time against it."""

    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.conn = connect(db_path)
        self.lock = threading.Lock()


def vat_rc2(line_totals):
    """The rule: 20% of the order subtotal, rounded to the nearest penny, halves up."""
    subtotal = sum(line_totals)
    return (subtotal * VAT_PERCENT + 50) // 100


def vat_rc1(line_totals):
    # PLANTED DEFECT D1 (rc1 only): VAT is worked out per line and the
    # fraction of a penny is cut off, so 999p gives 199p instead of 200p.
    return sum(int(line * VAT_PERCENT / 100) for line in line_totals)


def order_totals(line_totals, build):
    vat = vat_rc1(line_totals) if build == "rc1" else vat_rc2(line_totals)
    subtotal = sum(line_totals)
    return subtotal, vat, subtotal + vat
