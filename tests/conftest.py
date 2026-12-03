"""Shared fixtures. Every test gets a fresh database, so tests never depend on each other."""
import os
import sys
from pathlib import Path

import httpx
import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from orderdesk import make_app  # noqa: E402


def pytest_report_header(config):
    return f"Order Desk build under test: {os.environ.get('ORDERDESK_BUILD', 'rc2')}"


@pytest.fixture
def app(tmp_path):
    """A fresh app on its own SQLite file, so the db tests can open it separately."""
    return make_app(db_path=str(tmp_path / "orderdesk.sqlite3"))


@pytest.fixture
def client(app):
    """The app over HTTP: the WSGI server by default; with ORDERDESK_SERVER=fastapi the same handlers served by FastAPI
    (orderdesk.fastapi_app, 13 Nov 2026) through its ASGI test client."""
    if os.environ.get("ORDERDESK_SERVER") == "fastapi":
        from fastapi.testclient import TestClient
        from orderdesk.fastapi_app import fastapi_for
        with TestClient(fastapi_for(app), base_url="http://orderdesk.test") as c:
            yield c
        return
    transport = httpx.WSGITransport(app=app)
    with httpx.Client(transport=transport, base_url="http://orderdesk.test") as c:
        yield c


class Seed:
    """Creates test data through the public API, never by writing SQL."""

    def __init__(self, client):
        self.client = client
        self.count = 0

    def customer(self, name="Ada Lovelace", email=None):
        self.count += 1
        email = email or f"customer{self.count}@example.com"
        res = self.client.post("/api/customers", json={"name": name, "email": email})
        assert res.status_code == 201, res.text
        return res.json()

    def product(self, price, name=None, sku=None):
        self.count += 1
        res = self.client.post("/api/products", json={
            "sku": sku or f"SKU-{self.count}", "name": name or f"Product {self.count}",
            "unit_price_pence": price})
        assert res.status_code == 201, res.text
        return res.json()

    def order(self, customer, *lines, key=None):
        headers = {"Idempotency-Key": key} if key else {}
        res = self.client.post("/api/orders", headers=headers, json={
            "customer_id": customer["id"],
            "lines": [{"product_id": p["id"], "quantity": q} for p, q in lines]})
        assert res.status_code == 201, res.text
        return res.json()


@pytest.fixture
def seed(client):
    return Seed(client)


def pytest_collection_modifyitems(items):
    """Write each test's defect id into the JUnit XML, so tools/recount.py can map them."""
    for item in items:
        for mark in item.iter_markers("defect"):
            item.user_properties.append(("defect", mark.args[0]))
