"""The status flow new -> paid -> shipped, and cancelling (TC-18 to TC-21)."""
import pytest


@pytest.fixture
def order(seed):
    return seed.order(seed.customer(), (seed.product(1000), 1))


def move(client, order, status):
    return client.post(f"/api/orders/{order['id']}/status", json={"status": status})


def test_happy_path_new_paid_shipped(client, order):
    """TC-18"""
    assert move(client, order, "paid").json()["status"] == "paid"
    assert move(client, order, "shipped").json()["status"] == "shipped"
    assert client.get(f"/api/orders/{order['id']}").json()["status"] == "shipped"


@pytest.mark.parametrize("path", [["cancelled"], ["paid", "cancelled"]])
def test_cancel_is_allowed_before_shipping(client, order, path):
    """TC-19"""
    for status in path:
        assert move(client, order, status).status_code == 200
    assert client.get(f"/api/orders/{order['id']}").json()["status"] == "cancelled"


@pytest.mark.defect("D4")
def test_shipped_order_cannot_be_cancelled(client, order):
    """TC-20: guards defect D4. Once goods have left, cancel must be refused."""
    move(client, order, "paid")
    move(client, order, "shipped")
    res = move(client, order, "cancelled")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "illegal_transition"
    assert client.get(f"/api/orders/{order['id']}").json()["status"] == "shipped"


@pytest.mark.parametrize("path, refused", [
    ([], "shipped"),               # cannot skip payment
    ([], "new"),                   # same status is not a change
    (["paid"], "new"),             # no going back
    (["cancelled"], "paid"),       # cancelled is final
    (["cancelled"], "cancelled"),  # cancelling twice
])
def test_other_illegal_transitions_are_409(client, order, path, refused):
    """TC-20"""
    for status in path:
        assert move(client, order, status).status_code == 200
    assert move(client, order, refused).status_code == 409


def test_unknown_status_is_422(client, order):
    """TC-21"""
    res = move(client, order, "refunded")
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "status"


def test_status_of_missing_order_is_404(client):
    """TC-21"""
    assert client.post("/api/orders/999/status", json={"status": "paid"}).status_code == 404
