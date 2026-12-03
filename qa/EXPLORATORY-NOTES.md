# Exploratory session notes

**Build:** rc2 &nbsp;·&nbsp; **Date:** 10 November 2026 &nbsp;·&nbsp; **Python** 3.12.14, **SQLite** 3.53.1

**How it was run:** through the API client, in-process (httpx with
`WSGITransport`), not through a browser. The probes are saved as a script so
anyone can run the same session again:

```
python qa/sessions/exploratory_session.py > qa/sessions/exploratory-output.txt
```

The full captured output is in
[sessions/exploratory-output.txt](sessions/exploratory-output.txt). Quotes
below are copied from it.

## Charter

Explore order creation and the edges of the request contract on rc2, looking
for anything that lets a wrong order, or a confusing answer, reach the shop
owner. The scripted tests already cover the rules I wrote down; this session
is for the things I had not written down.

## What I tried, what I saw

**1. Names outside plain ASCII.** An Irish name with an accent and an emoji,
and an Arabic business name.

```
< 201 {"id": 2, "name": "Zoë Ó Briain 🙂", "email": "zoe@example.ie"}
< 201 {"id": 3, "name": "شركة النور", "email": "noor@example.com"}
```

Stored and returned unchanged. Fine.

**2. The biggest order the rules allow.** 50 lines, each 999 x 10,000,000p.

```
subtotal 499500000000, vat 99900000000, total 599400000000, lines 50
```

The maths holds (SQLite integers are 64-bit), but nothing stops an order of
almost six billion pounds. **Observation O-1:** there is no sanity limit on an
order total. A shop owner would want a warning well below that.

**3. The same product on two lines.**

```
lines: [(1, 1), (1, 2)]
```

Accepted as two separate lines. Not wrong, but a packing list would show the
mug twice. **Question Q-1** for the owner: merge into one line of 3, or keep?

**4. Types that look right but are not.**

```
> POST /api/orders {"customer_id": "1", ...}
< 422 {... "message": "customer_id must be an existing customer", "field": "customer_id"}
> POST /api/orders {... "quantity": 2.0}
< 422 {... "message": "quantity must be a whole number from 1 to 999", ...}
```

Both refused, which is right. But for `"1"` the message says the customer
does not exist, when customer 1 does exist; the real problem is the type.
**Observation O-2 (low):** misleading error message for a string id.

**5. Content-Type edges.**

```
> POST /api/customers [Content-Type: application/json; charset=utf-8] ...
< 201
> POST /api/customers [Content-Type: application/jsonp] ...
< 201 {"id": 5, "name": "Cy", "email": "cy@example.com"}
> POST /api/customers (no Content-Type)
< 415
```

The charset form is accepted, as it should be. `application/jsonp` is also
accepted. The check in `OrderDesk.read_json` only tests that the header
*starts with* `application/json`. **Finding F-1 (low):** loose media-type
check. Low impact here, because the body must still be valid JSON. Logged,
not fixed in rc2.

**6. Paging parameters typed by hand.**

```
GET /api/orders?per_page=%205     -> page=1 per_page=5 items=2
GET /api/orders?page=1&page=3     -> page=1 per_page=20 items=2
GET /api/orders?per_page=2.5      -> per_page must be a whole number
```

A leading space is tolerated. A repeated `page` silently uses the first one.
Harmless, noted.

**7. Replaying a key after the order has moved on.** Create with key
`abc-1`, mark the order paid, then send the same create again.

```
first answer status field: new; replay status field: paid
```

The replay returns the order as it is now, not a copy of the first answer.
**Observation O-3:** this is a design choice, and I think it is the more
useful one for a front end, but it should be written down in the API notes.
A key with a space (`abc 1`) is refused with a clear 422.

**8. Status changes with odd bodies.**

```
POST /status {}                 -> 422 "status must be one of new, paid, shipped, cancelled"
POST /status {"status": "PAID"} -> 422 (case matters)
POST /status {"status": "shipped", "note": "via courier"} -> 200
```

The unknown field `note` is dropped without a word. **Observation O-4:** a
caller may think the note was saved.

**9. Methods a proxy might send.**

```
HEAD /          -> 405
GET /api/orders/ -> 404 "no route for /api/orders/"
```

HEAD is not supported, and a trailing slash is a 404. Both are fine for a
small internal tool; both would trip some monitoring tools.

## Summary

| Ref | Kind | What | Severity | Action |
|---|---|---|---|---|
| F-1 | Finding | `application/jsonp` accepted as JSON | Low | Logged, not fixed in rc2 |
| O-1 | Observation | No upper limit on an order total | Medium for a real shop | Ask the owner for a limit |
| O-2 | Observation | String `customer_id` gives a "does not exist" message | Low | Separate the type message |
| O-3 | Observation | Idempotent replay returns current state | Info | Document it |
| O-4 | Observation | Unknown body fields are silently ignored | Low | Decide: refuse or document |
| Q-1 | Question | Same product on two lines | Info | Ask the owner |

No new defect of the size of the six planted ones turned up on rc2 in this
session. That is a statement about these probes only.
