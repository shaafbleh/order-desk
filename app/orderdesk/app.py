"""Order Desk WSGI application: a JSON API plus one HTML page."""
import hashlib
import json
import os
import re
import sqlite3
from urllib.parse import parse_qs

from . import page
from .store import Store, order_totals

STATUSES = ("new", "paid", "shipped", "cancelled")
TRANSITIONS = {
    "new": {"paid", "cancelled"},
    "paid": {"shipped", "cancelled"},
    "shipped": set(),
    "cancelled": set(),
}
MAX_BODY = 64 * 1024
SKU_RE = re.compile(r"^[A-Z0-9-]{1,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
KEY_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")


class Req:
    """What a handler needs from a request, whichever server delivered it (the WSGI server here; FastAPI in
    fastapi_app.py, 13 Nov 2026): the content type and declared length, the body, the query string and the headers."""

    def __init__(self, content_type, content_length, body, query_string, headers):
        self.content_type, self.content_length, self.body = content_type or "", content_length, body
        self.query_string, self.headers = query_string or "", {k.lower(): v for k, v in headers.items()}


class ApiError(Exception):
    def __init__(self, status, code, message, field=None, headers=()):
        super().__init__(message)
        self.status, self.code, self.message, self.field = status, code, message, field
        self.headers = list(headers)


def invalid(field, message):
    return ApiError(422, "validation_error", message, field)


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def text_field(body, field, max_len):
    value = body.get(field)
    if not isinstance(value, str) or not value.strip():
        raise invalid(field, f"{field} is required")
    value = value.strip()
    if len(value) > max_len:
        raise invalid(field, f"{field} must be at most {max_len} characters")
    return value


class OrderDesk:
    def __init__(self, db_path=":memory:", build=None):
        self.build = build or os.environ.get("ORDERDESK_BUILD", "rc2")
        if self.build not in ("rc1", "rc2"):
            raise ValueError("ORDERDESK_BUILD must be rc1 or rc2")
        self.store = Store(db_path)
        self.db = self.store.conn
        self.routes = [
            ("GET", r"/", self.index),
            ("GET", r"/api/health", self.health),
            ("GET", r"/api/customers", self.list_customers),
            ("POST", r"/api/customers", self.create_customer),
            ("GET", r"/api/customers/(\d+)", self.get_customer),
            ("GET", r"/api/products", self.list_products),
            ("POST", r"/api/products", self.create_product),
            ("PATCH", r"/api/products/(\d+)", self.update_product),
            ("GET", r"/api/orders", self.list_orders),
            ("POST", r"/api/orders", self.create_order),
            ("GET", r"/api/orders/(\d+)", self.get_order),
            ("POST", r"/api/orders/(\d+)/status", self.change_status),
        ]

    # ---- WSGI plumbing -------------------------------------------------
    def __call__(self, environ, start_response):
        method = environ["REQUEST_METHOD"]
        path = environ.get("PATH_INFO") or "/"
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        raw = environ["wsgi.input"].read(length) if 0 < length <= MAX_BODY else b""
        headers = {"idempotency-key": environ["HTTP_IDEMPOTENCY_KEY"]} if "HTTP_IDEMPOTENCY_KEY" in environ else {}
        req = Req(environ.get("CONTENT_TYPE"), length, raw, environ.get("QUERY_STRING", ""), headers)
        try:
            handler, args = self.route(method, path)
        except ApiError as err:
            status, body, headers = self.error(err)
        else:
            status, body, headers = self.dispatch(handler, req, args)
        if isinstance(body, str):
            payload, ctype = body.encode("utf-8"), "text/html; charset=utf-8"
        else:
            payload, ctype = json.dumps(body).encode("utf-8"), "application/json"
        reason = {200: "OK", 201: "Created", 400: "Bad Request", 404: "Not Found",
                  405: "Method Not Allowed", 409: "Conflict", 413: "Payload Too Large",
                  415: "Unsupported Media Type", 422: "Unprocessable Entity"}[status]
        start_response(f"{status} {reason}", [("Content-Type", ctype),
                       ("Content-Length", str(len(payload)))] + headers)
        return [payload]

    @staticmethod
    def error(err):
        error = {"status": err.status, "code": err.code, "message": err.message}
        if err.field:
            error["field"] = err.field
        return err.status, {"error": error}, err.headers

    def dispatch(self, handler, req, args):
        """Run one handler under the store lock: (status, body, headers), an ApiError turned into its JSON reply."""
        try:
            with self.store.lock:
                return handler(req, *args)
        except ApiError as err:
            return self.error(err)

    def route(self, method, path):
        allowed = []
        for verb, pattern, handler in self.routes:
            match = re.fullmatch(pattern, path)
            if match:
                if verb == method:
                    return handler, [int(g) for g in match.groups()]
                allowed.append(verb)
        if allowed:
            raise ApiError(405, "method_not_allowed", f"{method} is not allowed here",
                           headers=[("Allow", ", ".join(allowed))])
        raise ApiError(404, "not_found", f"no route for {path}")

    def read_json(self, req):
        if not req.content_type.startswith("application/json"):
            raise ApiError(415, "unsupported_media_type", "send the body as application/json")
        if req.content_length > MAX_BODY:
            raise ApiError(413, "too_large", f"body is over {MAX_BODY} bytes")
        try:
            body = json.loads(req.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "bad_json", "the body is not valid JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "bad_json", "the body must be a JSON object")
        return body

    def one(self, sql, args, what):
        row = self.db.execute(sql, args).fetchone()
        if row is None:
            raise ApiError(404, "not_found", f"{what} not found")
        return dict(row)

    # ---- pages and health ----------------------------------------------
    def index(self, req):
        customers = [dict(r) for r in self.db.execute("SELECT id, name, email FROM customers ORDER BY name")]
        products = [dict(r) for r in self.db.execute(
            "SELECT id, sku, name, unit_price_pence FROM products ORDER BY name")]
        return 200, page.render(customers, products, self.build), []

    def health(self, req):
        return 200, {"status": "ok", "build": self.build}, []

    # ---- customers -----------------------------------------------------
    def list_customers(self, req):
        rows = self.db.execute("SELECT id, name, email FROM customers ORDER BY id")
        return 200, {"items": [dict(r) for r in rows]}, []

    def get_customer(self, req, cid):
        return 200, self.one("SELECT id, name, email FROM customers WHERE id = ?", (cid,), "customer"), []

    def create_customer(self, req):
        body = self.read_json(req)
        name = text_field(body, "name", 100)
        email = text_field(body, "email", 254).lower()
        if not EMAIL_RE.match(email):
            raise invalid("email", "email does not look like an email address")
        try:
            cur = self.db.execute("INSERT INTO customers (name, email) VALUES (?, ?)", (name, email))
        except sqlite3.IntegrityError:
            raise ApiError(409, "conflict", "a customer with this email already exists", "email")
        return 201, {"id": cur.lastrowid, "name": name, "email": email}, \
            [("Location", f"/api/customers/{cur.lastrowid}")]

    # ---- products ------------------------------------------------------
    def list_products(self, req):
        rows = self.db.execute("SELECT id, sku, name, unit_price_pence FROM products ORDER BY id")
        return 200, {"items": [dict(r) for r in rows]}, []

    def check_price(self, body):
        price = body.get("unit_price_pence")
        if not is_int(price) or not 1 <= price <= 10_000_000:
            raise invalid("unit_price_pence", "unit_price_pence must be a whole number of pence from 1 to 10000000")
        return price

    def create_product(self, req):
        body = self.read_json(req)
        sku = text_field(body, "sku", 32).upper()
        if not SKU_RE.match(sku):
            raise invalid("sku", "sku may use only letters, digits and hyphens")
        name = text_field(body, "name", 100)
        price = self.check_price(body)
        try:
            cur = self.db.execute("INSERT INTO products (sku, name, unit_price_pence) VALUES (?, ?, ?)",
                                  (sku, name, price))
        except sqlite3.IntegrityError:
            raise ApiError(409, "conflict", "a product with this sku already exists", "sku")
        return 201, {"id": cur.lastrowid, "sku": sku, "name": name, "unit_price_pence": price}, \
            [("Location", f"/api/products/{cur.lastrowid}")]

    def update_product(self, req, pid):
        self.one("SELECT id FROM products WHERE id = ?", (pid,), "product")
        price = self.check_price(self.read_json(req))
        self.db.execute("UPDATE products SET unit_price_pence = ? WHERE id = ?", (price, pid))
        return 200, self.one("SELECT id, sku, name, unit_price_pence FROM products WHERE id = ?",
                             (pid,), "product"), []

    # ---- orders --------------------------------------------------------
    def order_view(self, oid):
        order = self.one(
            "SELECT o.id, o.customer_id, c.name AS customer_name, o.status, o.subtotal_pence, "
            "o.vat_pence, o.total_pence, o.created_at FROM orders o "
            "JOIN customers c ON c.id = o.customer_id WHERE o.id = ?", (oid,), "order")
        order["lines"] = [dict(r) for r in self.db.execute(
            "SELECT l.id, l.product_id, p.sku, p.name, l.quantity, l.unit_price_pence, "
            "l.line_total_pence FROM order_lines l JOIN products p ON p.id = l.product_id "
            "WHERE l.order_id = ? ORDER BY l.id", (oid,))]
        return order

    def get_order(self, req, oid):
        return 200, self.order_view(oid), []

    def list_orders(self, req):
        query = parse_qs(req.query_string)
        page_no = self.query_int(query, "page", 1, 1, 1_000_000)
        per_page = self.query_int(query, "per_page", 20, 1, 100)
        total = self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        rows = [dict(r) for r in self.db.execute(
            "SELECT o.id, o.customer_id, c.name AS customer_name, o.status, o.subtotal_pence, "
            "o.vat_pence, o.total_pence, o.created_at FROM orders o "
            "JOIN customers c ON c.id = o.customer_id ORDER BY o.id DESC LIMIT ? OFFSET ?",
            (per_page + 1, (page_no - 1) * per_page))]
        has_next = len(rows) > per_page
        if self.build == "rc1":
            # PLANTED DEFECT D2 (rc1 only): one extra row is fetched to learn
            # whether a next page exists, but it is never trimmed off, so the
            # last order on a page shows again at the top of the next page.
            items = rows
        else:
            items = rows[:per_page]
        return 200, {"items": items, "page": page_no, "per_page": per_page, "total": total,
                     "pages": max(1, -(-total // per_page)), "has_next": has_next}, []

    @staticmethod
    def query_int(query, name, default, low, high):
        values = query.get(name)
        if not values:
            return default
        try:
            value = int(values[0])
        except ValueError:
            raise invalid(name, f"{name} must be a whole number")
        if not low <= value <= high:
            raise invalid(name, f"{name} must be from {low} to {high}")
        return value

    def check_lines(self, body):
        lines = body.get("lines")
        if not isinstance(lines, list) or not 1 <= len(lines) <= 50:
            raise invalid("lines", "lines must be a list of 1 to 50 items")
        checked = []
        for i, line in enumerate(lines):
            if not isinstance(line, dict):
                raise invalid(f"lines[{i}]", "each line must be an object")
            pid, qty = line.get("product_id"), line.get("quantity")
            if not is_int(pid):
                raise invalid(f"lines[{i}].product_id", "product_id must be a whole number")
            if self.build == "rc1":
                # PLANTED DEFECT D3 (rc1 only): the type is checked but the
                # range is not, so 0 and negative quantities get through.
                ok = is_int(qty)
            else:
                ok = is_int(qty) and 1 <= qty <= 999
            if not ok:
                raise invalid(f"lines[{i}].quantity", "quantity must be a whole number from 1 to 999")
            product = self.db.execute("SELECT id, unit_price_pence FROM products WHERE id = ?",
                                      (pid,)).fetchone()
            if product is None:
                raise invalid(f"lines[{i}].product_id", f"product {pid} does not exist")
            checked.append((pid, qty, product["unit_price_pence"]))
        return checked

    def create_order(self, req):
        body = self.read_json(req)
        key = None
        if self.build != "rc1":
            # PLANTED DEFECT D5 lives in the rc1 branch: rc1 never reads the
            # Idempotency-Key header, so a double click makes two orders.
            key = req.headers.get("idempotency-key")
            if key is not None and not KEY_RE.match(key):
                raise invalid("Idempotency-Key", "Idempotency-Key must be 1 to 64 letters, digits or hyphens")
        request_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        if key is not None:
            seen = self.db.execute("SELECT id, request_hash FROM orders WHERE idempotency_key = ?",
                                   (key,)).fetchone()
            if seen is not None:
                if seen["request_hash"] != request_hash:
                    raise ApiError(409, "idempotency_conflict",
                                   "this Idempotency-Key was already used for a different order")
                return 200, self.order_view(seen["id"]), [("Idempotent-Replay", "true")]
        cid = body.get("customer_id")
        if not is_int(cid) or self.db.execute("SELECT 1 FROM customers WHERE id = ?", (cid,)).fetchone() is None:
            raise invalid("customer_id", "customer_id must be an existing customer")
        lines = self.check_lines(body)
        subtotal, vat, total = order_totals([qty * price for _, qty, price in lines], self.build)
        self.db.execute("BEGIN")
        try:
            cur = self.db.execute(
                "INSERT INTO orders (customer_id, subtotal_pence, vat_pence, total_pence, "
                "idempotency_key, request_hash) VALUES (?, ?, ?, ?, ?, ?)",
                (cid, subtotal, vat, total, key, request_hash))
            oid = cur.lastrowid
            self.db.executemany(
                "INSERT INTO order_lines (order_id, product_id, quantity, unit_price_pence, "
                "line_total_pence) VALUES (?, ?, ?, ?, ?)",
                [(oid, pid, qty, price, qty * price) for pid, qty, price in lines])
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return 201, self.order_view(oid), [("Location", f"/api/orders/{oid}")]

    def transition_allowed(self, current, new):
        if self.build == "rc1":
            # PLANTED DEFECT D4 (rc1 only): cancelling was special-cased and
            # only refuses an order that is already cancelled, so a shipped
            # order can be cancelled.
            if new == "cancelled":
                return current != "cancelled"
        return new in TRANSITIONS[current]

    def change_status(self, req, oid):
        body = self.read_json(req)
        order = self.one("SELECT id, status FROM orders WHERE id = ?", (oid,), "order")
        new = body.get("status")
        if new not in STATUSES:
            raise invalid("status", "status must be one of " + ", ".join(STATUSES))
        if not self.transition_allowed(order["status"], new):
            raise ApiError(409, "illegal_transition",
                           f"cannot change status from {order['status']} to {new}", "status")
        self.db.execute("UPDATE orders SET status = ? WHERE id = ?", (new, oid))
        return 200, self.order_view(oid), []


def make_app(db_path=":memory:", build=None):
    return OrderDesk(db_path=db_path, build=build)
