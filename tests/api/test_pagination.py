"""The order list and its pages (TC-22 to TC-24)."""
import pytest


@pytest.fixture
def twelve_orders(seed):
    customer, product = seed.customer(), seed.product(500)
    return [seed.order(customer, (product, 1))["id"] for _ in range(12)]


def page_ids(client, page, per_page):
    res = client.get(f"/api/orders?page={page}&per_page={per_page}")
    assert res.status_code == 200
    return res.json(), [o["id"] for o in res.json()["items"]]


@pytest.mark.defect("D2")
def test_walking_all_pages_returns_every_order_exactly_once(client, twelve_orders):
    """TC-22: guards defect D2. 12 orders, 5 per page: no order repeated, none missing."""
    seen, page = [], 1
    while True:
        body, ids = page_ids(client, page, 5)
        seen += ids
        if not body["has_next"]:
            break
        page += 1
    assert len(seen) == len(set(seen)), f"repeated orders across pages: {seen}"
    assert sorted(seen) == sorted(twelve_orders)
    assert page == 3


@pytest.mark.defect("D2")
def test_page_never_holds_more_than_per_page(client, twelve_orders):
    """TC-22: guards defect D2."""
    body, ids = page_ids(client, 1, 5)
    assert len(ids) == 5
    assert (body["total"], body["pages"], body["has_next"]) == (12, 3, True)


def test_list_is_newest_first(client, twelve_orders):
    """TC-23"""
    _, ids = page_ids(client, 1, 20)
    assert ids == sorted(twelve_orders, reverse=True)


def test_page_past_the_end_is_empty_not_an_error(client, twelve_orders):
    """TC-23"""
    body, ids = page_ids(client, 9, 5)
    assert ids == [] and body["total"] == 12 and body["has_next"] is False


@pytest.mark.parametrize("query", ["page=0", "page=-1", "page=abc", "per_page=0", "per_page=101"])
def test_bad_paging_parameters_are_422(client, query):
    """TC-24"""
    res = client.get(f"/api/orders?{query}")
    assert res.status_code == 422
