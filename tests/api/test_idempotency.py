"""Double submit protection with the Idempotency-Key header (TC-25 to TC-26)."""
import pytest


def post(client, body, key=None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post("/api/orders", json=body, headers=headers)


@pytest.fixture
def body(seed):
    return {"customer_id": seed.customer()["id"], "lines": [{"product_id": seed.product(999)["id"], "quantity": 1}]}


@pytest.mark.defect("D5")
def test_same_key_twice_makes_one_order(client, body):
    """TC-25: guards defect D5. The second call replays the first answer."""
    first = post(client, body, key="form-7f3a")
    second = post(client, body, key="form-7f3a")
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.headers.get("idempotent-replay") == "true"
    assert second.json()["id"] == first.json()["id"]
    assert client.get("/api/orders").json()["total"] == 1


@pytest.mark.defect("D5")
def test_same_key_with_a_different_order_is_409(client, body, seed):
    """TC-25: guards defect D5. A reused key must not silently create a different order."""
    post(client, body, key="form-7f3a")
    other = dict(body, lines=[{"product_id": body["lines"][0]["product_id"], "quantity": 5}])
    res = post(client, other, key="form-7f3a")
    assert res.status_code == 409
    assert client.get("/api/orders").json()["total"] == 1


def test_without_a_key_two_posts_are_two_orders(client, body):
    """TC-26: the key is opt-in; a client that sends none is not blocked."""
    assert post(client, body).status_code == 201
    assert post(client, body).status_code == 201
    assert client.get("/api/orders").json()["total"] == 2
