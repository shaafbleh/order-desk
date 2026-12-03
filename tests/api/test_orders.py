"""Creating orders: totals, VAT and validation (TC-10 to TC-17)."""
import pytest


def test_single_line_order_totals(client, seed):
    """TC-10: 3 x 1000p = 3000p subtotal, 600p VAT, 3600p total."""
    customer, product = seed.customer(), seed.product(1000)
    res = client.post("/api/orders", json={"customer_id": customer["id"],
                                           "lines": [{"product_id": product["id"], "quantity": 3}]})
    assert res.status_code == 201
    order = res.json()
    assert order["status"] == "new"
    assert (order["subtotal_pence"], order["vat_pence"], order["total_pence"]) == (3000, 600, 3600)
    assert order["lines"][0]["line_total_pence"] == 3000
    assert res.headers["location"] == f"/api/orders/{order['id']}"


def test_multi_line_order_totals(seed):
    """TC-11: 2 x 1000p + 1 x 500p = 2500p subtotal, 500p VAT, 3000p total."""
    customer = seed.customer()
    order = seed.order(customer, (seed.product(1000), 2), (seed.product(500), 1))
    assert [line["line_total_pence"] for line in order["lines"]] == [2000, 500]
    assert (order["subtotal_pence"], order["vat_pence"], order["total_pence"]) == (2500, 500, 3000)


@pytest.mark.defect("D1")
def test_vat_is_rounded_to_nearest_penny_on_the_subtotal(seed):
    """TC-12: 999p -> VAT 199.8p rounds to 200p, total 1199p. Guards defect D1."""
    order = seed.order(seed.customer(), (seed.product(999), 1))
    assert order["vat_pence"] == 200
    assert order["total_pence"] == 1199


@pytest.mark.defect("D1")
def test_vat_rounds_down_below_and_up_above_half_a_penny(seed):
    """TC-12: 2p -> 0.4p VAT rounds to 0p; 3p -> 0.6p rounds to 1p. Guards defect D1.

    At a 20% rate VAT is always a whole number of fifths of a penny, so an exact
    half penny cannot happen; these two cases pin both sides of the rounding.
    """
    customer = seed.customer()
    down = seed.order(customer, (seed.product(2), 1))
    up = seed.order(customer, (seed.product(3), 1))
    assert (down["vat_pence"], up["vat_pence"]) == (0, 1)


@pytest.mark.defect("D1")
def test_vat_over_many_lines_is_worked_out_once_on_the_subtotal(seed):
    """TC-12: three lines of 333p: subtotal 999p, VAT 200p, worked out once. Guards defect D1."""
    customer = seed.customer()
    order = seed.order(customer, (seed.product(333), 1), (seed.product(333), 1), (seed.product(333), 1))
    assert (order["subtotal_pence"], order["vat_pence"], order["total_pence"]) == (999, 200, 1199)


def test_unknown_customer_is_rejected(client, seed):
    """TC-13"""
    product = seed.product(500)
    res = client.post("/api/orders", json={"customer_id": 999, "lines": [{"product_id": product["id"], "quantity": 1}]})
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "customer_id"


def test_unknown_product_is_rejected_and_nothing_is_saved(client, seed):
    """TC-13: a bad second line must not leave a half-written order behind."""
    customer, product = seed.customer(), seed.product(500)
    res = client.post("/api/orders", json={"customer_id": customer["id"], "lines": [
        {"product_id": product["id"], "quantity": 1}, {"product_id": 999, "quantity": 1}]})
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "lines[1].product_id"
    assert client.get("/api/orders").json()["total"] == 0


@pytest.mark.parametrize("lines", [[], None, "MUG-01", [{"product_id": 1}] * 51])
def test_lines_must_be_a_list_of_1_to_50(client, seed, lines):
    """TC-14"""
    res = client.post("/api/orders", json={"customer_id": seed.customer()["id"], "lines": lines})
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "lines"


@pytest.mark.defect("D3")
@pytest.mark.parametrize("quantity", [0, -1, 1000])
def test_quantity_outside_1_to_999_is_rejected(client, seed, quantity):
    """TC-15: guards defect D3. A negative line would lower the bill."""
    customer, product = seed.customer(), seed.product(1000)
    res = client.post("/api/orders", json={"customer_id": customer["id"],
                                           "lines": [{"product_id": product["id"], "quantity": quantity}]})
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "lines[0].quantity"


@pytest.mark.parametrize("quantity", ["2", 1.5, True, None])
def test_quantity_must_be_a_whole_number(client, seed, quantity):
    """TC-16"""
    customer, product = seed.customer(), seed.product(1000)
    res = client.post("/api/orders", json={"customer_id": customer["id"],
                                           "lines": [{"product_id": product["id"], "quantity": quantity}]})
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "lines[0].quantity"


def test_unknown_order_is_404(client):
    """TC-17"""
    assert client.get("/api/orders/12345").status_code == 404
