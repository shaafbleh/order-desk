"""Page object for the single Order Desk page. Tests talk to this, not to selectors."""
from playwright.sync_api import Page, expect


class OrderDeskPage:
    def __init__(self, page: Page, base_url: str):
        self.page = page
        self.base_url = base_url
        self.message = page.get_by_test_id("message")
        self.rows = page.get_by_test_id("order-row")
        self.page_info = page.get_by_test_id("page-info")
        self.create_button = page.locator("#create")

    def open(self):
        self.page.goto(self.base_url + "/")
        expect(self.page_info).to_contain_text("Page")   # the list has loaded
        return self

    def fill_order(self, customer_name, product_label, quantity):
        self.page.select_option("#customer", label=customer_name)
        self.page.locator(".line-product").first.select_option(label=product_label)
        self.page.locator(".line-qty").first.fill(str(quantity))

    def create_order(self, customer_name, product_label, quantity=1):
        self.fill_order(customer_name, product_label, quantity)
        self.create_button.click()

    def row(self, order_id):
        return self.page.locator(f'[data-testid="order-row"][data-order-id="{order_id}"]')

    def status_of(self, order_id):
        return self.row(order_id).get_by_test_id("status")

    def total_of(self, order_id):
        return self.row(order_id).get_by_test_id("total")

    def press_action(self, order_id, action):
        self.row(order_id).locator(f'button[data-action="{action}"]').click()

    def actions_of(self, order_id):
        return self.row(order_id).locator("button[data-action]")

    def visible_order_ids(self):
        return [int(i) for i in self.rows.evaluate_all("rows => rows.map(r => r.dataset.orderId)")]

    def next_page(self):
        before = self.page_info.inner_text()
        self.page.locator("#next").click()
        expect(self.page_info).not_to_have_text(before)

    def customer_items(self):
        return self.page.get_by_test_id("customer")

    def customer_options(self):
        return self.page.locator("#customer option")
