"""Exploratory session on rc2, run through the in-process API client.

    python qa/sessions/exploratory_session.py > qa/sessions/exploratory-output.txt

Charter: explore order creation and the edges of the request contract on rc2,
looking for anything that lets a wrong order, or a confusing answer, reach the
shop owner. Each probe below was chosen after looking at the answer to the one
before it; the notes are in qa/EXPLORATORY-NOTES.md.
"""
from common import Session

s = Session("rc2")
s.call("POST", "/api/customers", {"name": "Ada Lovelace", "email": "ada@example.com"})
s.call("POST", "/api/products", {"sku": "MUG-01", "name": "Enamel mug", "unit_price_pence": 999})

print("\n--- 1. Names outside plain ASCII")
s.call("POST", "/api/customers", {"name": "Zoë Ó Briain 🙂", "email": "zoe@example.ie"})
s.call("POST", "/api/customers", {"name": "شركة النور", "email": "noor@example.com"})

print("\n--- 2. The biggest order the rules allow")
s.call("POST", "/api/products", {"sku": "BIG", "name": "Big item", "unit_price_pence": 10_000_000})
res = s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 2, "quantity": 999}] * 50},
             quiet_body=True)
o = res.json()
print(f"  subtotal {o['subtotal_pence']}, vat {o['vat_pence']}, total {o['total_pence']}, lines {len(o['lines'])}")

print("\n--- 3. The same product on two lines")
res = s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 1},
                                                                   {"product_id": 1, "quantity": 2}]}, quiet_body=True)
print(f"  lines: {[(l['product_id'], l['quantity']) for l in res.json()['lines']]}")

print("\n--- 4. Types that look right but are not")
s.call("POST", "/api/orders", {"customer_id": "1", "lines": [{"product_id": 1, "quantity": 1}]})
s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 2.0}]})
s.call("POST", "/api/orders", {"customer_id": 1, "lines": [{"product_id": -1, "quantity": 1}]})

print("\n--- 5. Content-Type edges")
s.call("POST", "/api/customers", raw=b'{"name": "Bo", "email": "bo@example.com"}',
       headers={"Content-Type": "application/json; charset=utf-8"})
s.call("POST", "/api/customers", raw=b'{"name": "Cy", "email": "cy@example.com"}',
       headers={"Content-Type": "application/jsonp"})
s.call("POST", "/api/customers", raw=b'{"name": "Di", "email": "di@example.com"}', headers={})

print("\n--- 6. Paging parameters typed by hand")
for q in ("per_page=%205", "page=1&page=3", "per_page=2.5"):
    res = s.call("GET", f"/api/orders?{q}", quiet_body=True)
    if res.status_code == 200:
        b = res.json()
        print(f"  page={b['page']} per_page={b['per_page']} items={len(b['items'])}")
    else:
        print(f"  {res.json()['error']['message']}")

print("\n--- 7. Replaying a key after the order has moved on")
body = {"customer_id": 1, "lines": [{"product_id": 1, "quantity": 1}]}
first = s.call("POST", "/api/orders", body, headers={"Idempotency-Key": "abc-1"}, quiet_body=True)
oid = first.json()["id"]
s.call("POST", f"/api/orders/{oid}/status", {"status": "paid"}, quiet_body=True)
again = s.call("POST", "/api/orders", body, headers={"Idempotency-Key": "abc-1"}, quiet_body=True)
print(f"  first answer status field: {first.json()['status']}; replay status field: {again.json()['status']}")
s.call("POST", "/api/orders", dict(body, customer_id=1), headers={"Idempotency-Key": "abc 1"})

print("\n--- 8. Status changes with odd bodies")
s.call("POST", f"/api/orders/{oid}/status", {})
s.call("POST", f"/api/orders/{oid}/status", {"status": "PAID"})
s.call("POST", f"/api/orders/{oid}/status", {"status": "shipped", "note": "via courier"}, quiet_body=True)

print("\n--- 9. Methods the page or a proxy might send")
s.call("HEAD", "/")
s.call("GET", "/api/orders/")
