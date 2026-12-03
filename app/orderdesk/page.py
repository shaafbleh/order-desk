"""The single HTML page: server-rendered pick lists; the rest is web/orderdesk.ts, strict TypeScript compiled by tsc
to web/orderdesk.js and inlined here (13 Nov 2026; the page's behaviour is unchanged, proved by tests/ui)."""
import json
import os
from html import escape
from pathlib import Path

SCRIPT = (Path(__file__).parent / "web" / "orderdesk.js").read_text(encoding="utf-8")


def customer_option(customer):
    return f'<option value="{customer["id"]}">{escape(customer["name"])}</option>'


def customer_item(customer, build):
    if build == "rc1":
        # PLANTED DEFECT D6 (rc1 only): the customer name goes into the page
        # as raw HTML, so a name like <img src=x onerror=...> becomes live markup.
        name = customer["name"]
    else:
        name = escape(customer["name"])
    return f'<li data-testid="customer">{name} <small>{escape(customer["email"])}</small></li>'


def product_option(product):
    price = f'£{product["unit_price_pence"] / 100:.2f}'
    return (f'<option value="{product["id"]}">{escape(product["name"])} '
            f'({escape(product["sku"])}, {price})</option>')


def render(customers, products, build):
    if os.environ.get("ORDERDESK_UI") == "react":
        return render_react(customers, products, build)
    customer_html = "\n".join(customer_option(c) for c in customers)
    customer_list = "\n".join(customer_item(c, build) for c in customers)
    product_html = "\n".join(product_option(p) for p in products)
    return (TEMPLATE.replace("{{BUILD}}", escape(build))
            .replace("{{CUSTOMERS}}", customer_html)
            .replace("{{PRODUCTS}}", product_html)
            .replace("{{CUSTOMER_LIST}}", customer_list)
            .replace("{{SCRIPT}}", SCRIPT))


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Order Desk</title>
<style>
  body { font: 15px/1.4 system-ui, sans-serif; margin: 0 auto; max-width: 60rem; padding: 1rem; color: #1d2733; }
  h1 { font-size: 1.4rem; } h2 { font-size: 1.1rem; margin-top: 1.6rem; }
  .build { font-size: .8rem; background: #e8eef5; padding: .1rem .4rem; border-radius: .3rem; }
  form, table { width: 100%; } .line { display: flex; gap: .5rem; margin: .3rem 0; }
  select, input, button { font: inherit; padding: .3rem .5rem; }
  table { border-collapse: collapse; } th, td { text-align: left; padding: .35rem; border-bottom: 1px solid #d5dde6; }
  td.money { text-align: right; font-variant-numeric: tabular-nums; }
  #message { min-height: 1.4rem; margin: .5rem 0; } #message.error { color: #a1260d; }
  .pager { display: flex; gap: .8rem; align-items: center; margin-top: .6rem; }
</style>
</head>
<body>
<h1>Order Desk <span class="build" data-testid="build">build {{BUILD}}</span></h1>

<h2>New order</h2>
<form id="order-form" novalidate>
  <label>Customer <select id="customer" name="customer">{{CUSTOMERS}}</select></label>
  <div id="lines">
    <div class="line">
      <select class="line-product" aria-label="Product">{{PRODUCTS}}</select>
      <input class="line-qty" type="number" value="1" aria-label="Quantity">
    </div>
  </div>
  <button type="button" id="add-line">Add line</button>
  <button type="submit" id="create">Create order</button>
</form>
<div id="message" role="status" data-testid="message"></div>

<h2>Orders</h2>
<table>
  <thead><tr><th>Order</th><th>Customer</th><th>Status</th><th>Total</th><th>Actions</th></tr></thead>
  <tbody id="orders"></tbody>
</table>
<div class="pager">
  <button type="button" id="prev">Previous</button>
  <span id="page-info" data-testid="page-info"></span>
  <button type="button" id="next">Next</button>
</div>

<h2>Customers</h2>
<ul id="customers">{{CUSTOMER_LIST}}</ul>

<script>
{{SCRIPT}}
</script>
</body>
</html>
"""


# ---- React front end (ORDERDESK_UI=react, 13 Nov 2026) ----------------------------------------------------------------
# The heading and the customer list stay server-rendered (the faulty build's D6 lives there); React renders the order form,
# the message, the orders table and the pager from the embedded data. web-react/dist/orderdesk-react.js is built by
# `npm run build` in web-react (esbuild) and checked by ci.sh.
REACT_TEMPLATE = TEMPLATE[:TEMPLATE.index("<h2>New order</h2>")] + """<div id="app"></div>

<h2>Customers</h2>
<ul id="customers">{{CUSTOMER_LIST}}</ul>
<script type="application/json" id="initial-data">{{INITIAL}}</script>
<script>
{{REACT}}
</script>
</body>
</html>
"""


def script_json(value):
    """JSON safe inside a <script> element: <, > and & escaped, so a name like </script><img ...> stays text."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_react(customers, products, build):
    bundle = (Path(__file__).parent / "web-react" / "dist" / "orderdesk-react.js").read_text(encoding="utf-8")
    initial = {"customers": [{"id": c["id"], "name": c["name"]} for c in customers],
               "products": [{"id": p["id"], "sku": p["sku"], "name": p["name"], "unit_price_pence": p["unit_price_pence"]} for p in products]}
    customer_list = "\n".join(customer_item(c, build) for c in customers)
    return (REACT_TEMPLATE.replace("{{BUILD}}", escape(build))
            .replace("{{CUSTOMER_LIST}}", customer_list)
            .replace("{{INITIAL}}", script_json(initial))
            .replace("{{REACT}}", bundle))
