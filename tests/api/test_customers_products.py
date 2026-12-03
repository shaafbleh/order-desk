"""Customers and products (TC-05 to TC-09)."""
import pytest


def test_create_customer_returns_201_and_location(client):
    """TC-05"""
    res = client.post("/api/customers", json={"name": "  Ada Lovelace ", "email": "Ada@Example.com"})
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Ada Lovelace"          # trimmed
    assert body["email"] == "ada@example.com"      # stored lower-case
    assert res.headers["location"] == f"/api/customers/{body['id']}"
    assert client.get(res.headers["location"]).json() == body


@pytest.mark.parametrize("payload, field", [
    ({"email": "a@example.com"}, "name"),
    ({"name": "   ", "email": "a@example.com"}, "name"),
    ({"name": "Ada", "email": "not-an-email"}, "email"),
    ({"name": "A" * 101, "email": "a@example.com"}, "name"),
])
def test_customer_validation_names_the_field(client, payload, field):
    """TC-06: a 422 says which field is wrong, so the front end can show it."""
    res = client.post("/api/customers", json=payload)
    assert res.status_code == 422
    assert res.json()["error"]["field"] == field


def test_duplicate_customer_email_is_409(client):
    """TC-06"""
    client.post("/api/customers", json={"name": "Ada", "email": "ada@example.com"})
    res = client.post("/api/customers", json={"name": "Ada 2", "email": "ADA@example.com"})
    assert res.status_code == 409


def test_unknown_customer_is_404(client):
    """TC-05"""
    assert client.get("/api/customers/999").status_code == 404


@pytest.mark.parametrize("price", [0, -100, 9.99, "999", True, None])
def test_product_price_must_be_positive_whole_pence(client, price):
    """TC-07: prices are integers in pence; floats, strings and booleans are refused."""
    res = client.post("/api/products", json={"sku": "MUG-01", "name": "Mug", "unit_price_pence": price})
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "unit_price_pence"


def test_duplicate_sku_is_409(client, seed):
    """TC-08"""
    seed.product(999, sku="MUG-01")
    res = client.post("/api/products", json={"sku": "mug-01", "name": "Mug", "unit_price_pence": 500})
    assert res.status_code == 409


def test_price_change_does_not_rewrite_past_orders(client, seed):
    """TC-09: an order keeps the price it was placed at."""
    customer, mug = seed.customer(), seed.product(1000)
    order = seed.order(customer, (mug, 2))
    res = client.patch(f"/api/products/{mug['id']}", json={"unit_price_pence": 1500})
    assert res.status_code == 200 and res.json()["unit_price_pence"] == 1500
    again = client.get(f"/api/orders/{order['id']}").json()
    assert again["lines"][0]["unit_price_pence"] == 1000
    assert again["total_pence"] == order["total_pence"] == 2400
