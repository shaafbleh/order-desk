"""Run Order Desk locally: python -m orderdesk (from the app/ folder)."""
import os

from .app import make_app
from .server import serve

DEMO_CUSTOMERS = [("Ada Lovelace", "ada@example.com"), ("Grace Hopper", "grace@example.com")]
DEMO_PRODUCTS = [("MUG-01", "Enamel mug", 999), ("TEA-250", "Loose tea 250g", 650),
                 ("CARD-05", "Greeting card", 275)]


def main():
    app = make_app(db_path=os.environ.get("ORDERDESK_DB", ":memory:"))
    if app.db.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 0:
        app.db.executemany("INSERT INTO customers (name, email) VALUES (?, ?)", DEMO_CUSTOMERS)
        app.db.executemany("INSERT INTO products (sku, name, unit_price_pence) VALUES (?, ?, ?)",
                           DEMO_PRODUCTS)
    host, port = "127.0.0.1", int(os.environ.get("ORDERDESK_PORT", "8000"))
    server = serve(app, host, port)
    print(f"Order Desk build {app.build} on http://{host}:{port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
