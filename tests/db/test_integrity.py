"""Database checks (TC-28 to TC-33).

These tests open the SQLite file with their own read-only connection, separate
from the app's, and check what was actually stored. The recount does not reuse
any app code: it works the totals out again in SQL.
"""
import sqlite3

import pytest

RECOUNT_SQL = """
WITH lines AS (
    SELECT order_id, SUM(quantity * unit_price_pence) AS subtotal
    FROM order_lines GROUP BY order_id
)
SELECT o.id,
       o.subtotal_pence, o.vat_pence, o.total_pence,
       l.subtotal                                   AS re_subtotal,
       (l.subtotal * 20 + 50) / 100                 AS re_vat,
       l.subtotal + (l.subtotal * 20 + 50) / 100    AS re_total
FROM orders o JOIN lines l ON l.order_id = o.id
ORDER BY o.id
"""

# Prices picked to hit fractions of a penny of VAT: .2, .4, .6, .8 and whole.
PRICES = [999, 1, 2, 3, 4, 333, 1250, 4999, 15, 12345]


def readonly(app):
    conn = sqlite3.connect(f"file:{app.store.db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


@pytest.fixture
def workload(client, seed):
    """A realistic mix of orders, built only through the API."""
    customers = [seed.customer(name=n) for n in ("Ada", "Grace", "Alan")]
    products = [seed.product(p) for p in PRICES]
    orders = []
    for i, product in enumerate(products):
        lines = [(product, 1 + i % 3)]
        if i % 2:
            lines.append((products[(i + 3) % len(products)], 2))
        orders.append(seed.order(customers[i % 3], *lines))
    client.post(f"/api/orders/{orders[0]['id']}/status", json={"status": "paid"})
    client.post(f"/api/orders/{orders[1]['id']}/status", json={"status": "cancelled"})
    return orders


def test_app_connection_enforces_foreign_keys(app):
    """TC-28: SQLite leaves foreign keys off unless each connection turns them on."""
    assert app.db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_orphan_order_line_is_refused(app):
    """TC-28: a line pointing at an order that does not exist cannot be stored."""
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        app.db.execute("INSERT INTO order_lines (order_id, product_id, quantity, unit_price_pence, "
                       "line_total_pence) VALUES (9999, 9999, 1, 100, 100)")


def test_no_foreign_key_or_integrity_problems_after_workload(app, workload):
    """TC-29"""
    with readonly(app) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_unknown_status_cannot_be_stored(app, workload):
    """TC-29: the CHECK constraint is the last guard behind the API."""
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        app.db.execute("UPDATE orders SET status = 'lost' WHERE id = ?", (workload[0]["id"],))


@pytest.mark.defect("D1")
def test_independent_recount_matches_stored_and_reported_totals(app, client, workload):
    """TC-30: guards defect D1. SQL recount == stored totals == what the API reports."""
    with readonly(app) as conn:
        rows = [dict(r) for r in conn.execute(RECOUNT_SQL)]
    assert len(rows) == len(workload)
    mismatches = []
    for row in rows:
        api = client.get(f"/api/orders/{row['id']}").json()
        recount = (row["re_subtotal"], row["re_vat"], row["re_total"])
        stored = (row["subtotal_pence"], row["vat_pence"], row["total_pence"])
        reported = (api["subtotal_pence"], api["vat_pence"], api["total_pence"])
        if not recount == stored == reported:
            mismatches.append({"order": row["id"], "recount": recount, "stored": stored, "api": reported})
    assert mismatches == []


def test_line_totals_are_quantity_times_price(app, workload):
    """TC-31"""
    with readonly(app) as conn:
        bad = conn.execute("SELECT id FROM order_lines "
                           "WHERE line_total_pence != quantity * unit_price_pence").fetchall()
    assert bad == []


@pytest.mark.defect("D3")
def test_no_line_with_quantity_below_one_is_ever_stored(app, client, seed):
    """TC-32: guards defect D3 from the storage side, whatever the API answered."""
    customer, product = seed.customer(), seed.product(1000)
    for quantity in (0, -3):
        client.post("/api/orders", json={"customer_id": customer["id"],
                                         "lines": [{"product_id": product["id"], "quantity": quantity}]})
    with readonly(app) as conn:
        assert conn.execute("SELECT COUNT(*) FROM order_lines WHERE quantity < 1").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM orders WHERE total_pence <= 0").fetchone()[0] == 0


@pytest.mark.defect("D5")
def test_a_double_submit_leaves_one_order_row(app, client, seed):
    """TC-33: guards defect D5 from the storage side."""
    body = {"customer_id": seed.customer()["id"], "lines": [{"product_id": seed.product(500)["id"], "quantity": 1}]}
    for _ in range(2):
        client.post("/api/orders", json=body, headers={"Idempotency-Key": "dbl-click-1"})
    with readonly(app) as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1
        keys = conn.execute("SELECT idempotency_key FROM orders").fetchall()
    assert [k[0] for k in keys] == ["dbl-click-1"]
