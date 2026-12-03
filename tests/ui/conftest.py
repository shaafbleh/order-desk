"""UI fixtures: start the app on a free local port, and drive it with Chromium.

One command runs the whole suite: pytest tests/ui. Nothing needs to be started
by hand. Set HEADED=1 to watch the browser.
"""
import os
import threading

import pytest
from playwright.sync_api import sync_playwright

from orderdesk.server import serve

from .pages import OrderDeskPage


@pytest.fixture
def live_server(app):
    server = serve(app, "127.0.0.1", 0, quiet=True)   # port 0: the OS picks a free port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=os.environ.get("HEADED") != "1")
        yield browser
        browser.close()


@pytest.fixture
def desk(browser, live_server):
    context = browser.new_context()
    page = context.new_page()
    page.set_default_timeout(5000)
    yield OrderDeskPage(page, live_server)
    context.close()
