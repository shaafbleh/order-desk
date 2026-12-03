"""Browser tests for the Order Desk page (TC-34 to TC-42).

Data is set up through the API (the `seed` fixture talks to the same app the
browser sees), and every check is made through the page.
"""
import re

import pytest
from playwright.sync_api import expect

NASTY = '<img src=x onerror="window.__pwned=1">Ada'


def label(product):
    return f"{product['name']} ({product['sku']}, £{product['unit_price_pence'] / 100:.2f})"


@pytest.fixture
def shop(seed):
    """Two customers and two products, made through the API."""
    return {
        "ada": seed.customer(name="Ada Lovelace"),
        "grace": seed.customer(name="Grace Hopper"),
        "mug": seed.product(999, name="Enamel mug", sku="MUG-01"),
        "tea": seed.product(650, name="Loose tea", sku="TEA-250"),
    }


def test_page_loads_with_build_and_empty_list(desk, shop, app):
    """TC-34"""
    desk.open()
    expect(desk.page.get_by_test_id("build")).to_have_text(f"build {app.build}")
    expect(desk.rows).to_have_count(0)
    expect(desk.page_info).to_have_text("Page 1 of 1 (0 orders)")


def test_create_order_shows_it_in_the_list(desk, shop, client):
    """TC-35"""
    desk.open()
    desk.create_order("Grace Hopper", label(shop["tea"]), 2)
    expect(desk.message).to_have_text(re.compile(r"Order #\d+ created, total £15\.60"))
    order = client.get("/api/orders").json()["items"][0]
    expect(desk.rows).to_have_count(1)
    expect(desk.row(order["id"])).to_contain_text("Grace Hopper")
    expect(desk.status_of(order["id"])).to_have_text("new")


@pytest.mark.defect("D1")
def test_total_on_screen_uses_rounded_vat(desk, shop, client):
    """TC-36: guards defect D1 where the owner sees it. 1 x 999p -> 1199p."""
    desk.open()
    desk.create_order("Ada Lovelace", label(shop["mug"]), 1)
    expect(desk.message).to_contain_text("created")
    order_id = client.get("/api/orders").json()["items"][0]["id"]
    expect(desk.total_of(order_id)).to_have_text("£11.99")


def test_status_buttons_follow_the_flow(desk, shop, seed):
    """TC-37: pay, then ship; a shipped order offers no actions at all."""
    order = seed.order(shop["ada"], (shop["mug"], 1))
    desk.open()
    expect(desk.actions_of(order["id"])).to_have_text(["Mark paid", "Cancel"])
    desk.press_action(order["id"], "paid")
    expect(desk.status_of(order["id"])).to_have_text("paid")
    expect(desk.actions_of(order["id"])).to_have_text(["Mark shipped", "Cancel"])
    desk.press_action(order["id"], "shipped")
    expect(desk.status_of(order["id"])).to_have_text("shipped")
    expect(desk.actions_of(order["id"])).to_have_count(0)


def test_cancel_a_new_order(desk, shop, seed):
    """TC-38"""
    order = seed.order(shop["ada"], (shop["tea"], 1))
    desk.open()
    desk.press_action(order["id"], "cancelled")
    expect(desk.status_of(order["id"])).to_have_text("cancelled")
    expect(desk.message).to_have_text(f"Order #{order['id']} is now cancelled")


@pytest.mark.defect("D3")
def test_quantity_zero_shows_an_error_and_saves_nothing(desk, shop, client):
    """TC-39: guards defect D3. The page has no min= on the field; the server is the guard."""
    desk.open()
    desk.create_order("Ada Lovelace", label(shop["mug"]), 0)
    expect(desk.message).to_have_text("quantity must be a whole number from 1 to 999")
    expect(desk.message).to_have_class("error")
    assert client.get("/api/orders").json()["total"] == 0


@pytest.mark.defect("D6")
def test_customer_name_with_html_is_shown_as_text(desk, seed, shop):
    """TC-40: guards defect D6. The name must show as typed and must not run."""
    nasty = seed.customer(name=NASTY)
    seed.order(nasty, (shop["mug"], 1))
    desk.open()
    expect(desk.customer_items().filter(has_text="window.__pwned")).to_have_count(1)
    expect(desk.rows.first).to_contain_text(NASTY)
    assert NASTY in desk.customer_options().all_inner_texts()
    assert desk.page.locator("#customers img").count() == 0
    assert desk.page.evaluate("window.__pwned") is None


def test_product_name_with_html_is_shown_as_text(desk, seed, shop):
    """Added 13 Nov 2026 with the React front end: a product name is data, never markup, whichever front end draws the
    pick list. It shows as typed in the product list, and no element is made from it."""
    seed.product(100, name="<b>Mug</b>", sku="BOLD-1")
    desk.open()
    texts = desk.page.locator(".line-product").first.locator("option").all_inner_texts()
    assert "<b>Mug</b> (BOLD-1, £1.00)" in texts
    assert desk.page.locator("#lines b, #app b").count() == 0


@pytest.mark.defect("D5")
def test_double_click_on_create_makes_one_order(desk, shop, client):
    """TC-41: guards defect D5. Both clicks carry the same Idempotency-Key."""
    desk.open()
    desk.fill_order("Ada Lovelace", label(shop["mug"]), 1)
    statuses = []
    desk.page.on("response", lambda r: statuses.append(r.status)
                 if r.request.method == "POST" and r.url.endswith("/api/orders") else None)
    desk.create_button.dblclick()
    for _ in range(100):                      # up to 5 s for both answers to arrive
        if len(statuses) >= 2:
            break
        desk.page.wait_for_timeout(50)
    assert len(statuses) == 2, f"the double click sent {len(statuses)} request(s), not 2"
    assert sorted(statuses) == [200, 201]     # one created, one replayed
    desk.page.reload()
    expect(desk.page_info).to_have_text("Page 1 of 1 (1 orders)")
    expect(desk.rows).to_have_count(1)
    assert client.get("/api/orders").json()["total"] == 1


@pytest.mark.defect("D2")
def test_paging_shows_every_order_once(desk, shop, seed):
    """TC-42: guards defect D2. 12 orders at 10 a page: 10 then 2, no repeats."""
    made = [seed.order(shop["ada"], (shop["tea"], 1))["id"] for _ in range(12)]
    desk.open()
    first = desk.visible_order_ids()
    desk.next_page()
    second = desk.visible_order_ids()
    assert len(first) == 10
    assert len(second) == 2
    assert not set(first) & set(second)
    assert sorted(first + second) == sorted(made)
    expect(desk.page.locator("#next")).to_be_disabled()
