"""The HTML page as served (TC-27)."""
import os

import pytest

NASTY = '<img src=x onerror="window.__pwned=1">Ada'


def test_page_is_served_as_html(client, app):
    """TC-27"""
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert f"build {app.build}" in res.text


@pytest.mark.defect("D6")
def test_customer_name_is_escaped_in_the_page(client, seed):
    """TC-27: guards defect D6. A name is data, never markup."""
    seed.customer(name=NASTY)
    html = client.get("/").text
    assert NASTY not in html
    assert "&lt;img src=x onerror=&quot;window.__pwned=1&quot;&gt;Ada" in html


def test_product_name_is_escaped_in_the_page(client, seed):
    """TC-27. The raw markup never appears in the page. The plain page carries the name HTML-escaped in its <option>; the
    React page (ORDERDESK_UI=react, 13 Nov 2026) carries it JSON-escaped in its data block, and React writes it as text
    (shown by tests/ui test_product_name_with_html_is_shown_as_text)."""
    seed.product(100, name="<b>Mug</b>")
    html = client.get("/").text
    assert "<b>Mug</b>" not in html
    if os.environ.get("ORDERDESK_UI") == "react":
        assert "\\u003cb\\u003eMug\\u003c/b\\u003e" in html
    else:
        assert "&lt;b&gt;Mug&lt;/b&gt;" in html
