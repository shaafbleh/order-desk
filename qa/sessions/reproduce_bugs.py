"""Reproduce the six rc1 defects, then run the same steps on rc2.

    python qa/sessions/reproduce_bugs.py > qa/sessions/repro-output.txt
"""
import platform
import re
import sqlite3

from common import Session


def setup(s, price=999):
    s.call("POST", "/api/customers", {"name": "Ada Lovelace", "email": "ada@example.com"})
    s.call("POST", "/api/products", {"sku": "MUG-01", "name": "Enamel mug", "unit_price_pence": price})


def bug1(s):
    setup(s)
    s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 1}]})


def bug2(s):
    setup(s, 500)
    for _ in range(12):
        s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 1}]}, show=False)
    print("(12 orders created, ids 1 to 12)")
    for page in (1, 2, 3):
        res = s.call("GET", f"/api/orders?page={page}&per_page=5", quiet_body=True)
        body = res.json()
        print(f"  page {page}: ids {[o['id'] for o in body['items']]}  has_next={body['has_next']}")


def bug3(s):
    setup(s)
    s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 0}]})
    s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": -2}]})


def bug4(s):
    setup(s)
    s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 1}]}, show=False)
    print("(order 1 created)")
    for status in ("paid", "shipped", "cancelled"):
        s.call("POST", "/api/orders/1/status", {"status": status})


def bug5(s):
    setup(s)
    body = {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 1}]}
    for _ in range(2):
        s.call("POST", "/api/orders", body, headers={"Idempotency-Key": "form-7f3a"})
    s.call("GET", "/api/orders", quiet_body=True)
    print(f"  total orders: {s.http.get('/api/orders').json()['total']}")


def bug6(s):
    s.call("POST", "/api/customers", {"name": '<img src=x onerror="alert(document.cookie)">Ada',
                                      "email": "ada@example.com"})
    html = s.call("GET", "/").text
    print("  customer list in the page: " + re.search(r'<li data-testid="customer">.*?</li>', html).group(0))


if __name__ == "__main__":
    print(f"Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}, {platform.system()} {platform.machine()}")
    for n, fn in enumerate([bug1, bug2, bug3, bug4, bug5, bug6], start=1):
        for build in ("rc1", "rc2"):
            print(f"\n=== BUG-00{n} on {build} ===")
            fn(Session(build))
