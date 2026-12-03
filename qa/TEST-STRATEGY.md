# Test strategy: Order Desk

Order Desk is a small order-management app I built as a test target for this
self-initiated portfolio project. A small shop uses it to record customers,
products and orders, and to move each order from new to paid to shipped.

The first release candidate, **rc1**, carries six defects that I planted on
purpose. They are the kinds of defect I expect in real systems. **rc2** fixes
all six. This strategy is written as if rc1 had just landed on my desk.

## 1. What would hurt a small shop most

I ranked each risk by two things: how badly it hurts the owner if it gets out,
and how likely it is in code like this. Testing effort follows the ranking.

| Rank | Risk | Harm to the owner | Likelihood | Planted? |
|---|---|---|---|---|
| 1 | Money is wrong: VAT, totals, line sums | Wrong invoices, wrong VAT return, lost trust | High: rounding is easy to get wrong | D1 |
| 2 | Bad input is stored: zero or negative quantities | A negative line lowers a bill; stock and reports go wrong | High | D3 |
| 3 | Duplicate orders from a double click or a retry | Customer charged or shipped twice | High on slow networks | D5 |
| 4 | Illegal status change: cancel after shipping | Goods gone, order shows cancelled, refund paid | Medium | D4 |
| 5 | Script injection through a customer name | Someone else's script runs in the owner's admin page | Medium, impact severe | D6 |
| 6 | Lists hide or repeat orders across pages | An order is missed or worked twice | Medium | D2 |
| 7 | Stored data drifts from what the API says | Reports and the screen disagree | Low, but silent | covered by the recount |
| 8 | Unclear errors | Staff cannot fix their own mistakes | Medium, low harm | |

## 2. What I test first, and how

**Money first.** Every total is checked in three places:

1. The API answer (tests/api/test_orders.py).
2. What is stored in SQLite, read through a separate read-only connection.
3. An **independent recount**: a SQL query that works out subtotal, VAT and
   total again from the order lines, with no app code involved. The recount
   must equal both the stored totals and the API answer
   (tests/db/test_integrity.py, TC-30).

VAT rule for this app: 20% of the order subtotal, rounded to the nearest penny.
At 20% the VAT is always a whole number of fifths of a penny, so an exact half
penny cannot happen. I test both sides of the rounding (0.4p down, 0.6p up)
and a case where per-line rounding and order-level rounding give different
answers (three lines of 333p).

**Then the guards on input and state.** Boundary values for quantity
(0, -1, 1000 refused; types like "2", 1.5 and true refused). Every status
transition, legal and illegal, is listed and tested.

**Then repeat submission.** Same Idempotency-Key twice must give one order. A
reused key with a different body must be refused, not silently ignored. In the
browser, a real double click must send two requests and still give one order;
the test checks that two requests really went out, so it cannot pass by
accident.

**Then the page.** HTML in a customer name must show as text. The API suite
checks the HTML the server sends. The UI suite checks the live page: the name
shows as typed, no `<img>` element exists, and the script did not run.

**Then paging.** Walk every page and check each order shows exactly once.

## 3. Levels and tools

| Level | Tool | Why this level |
|---|---|---|
| API | pytest + httpx, in-process through `httpx.WSGITransport` | Fast (the whole suite runs in well under a second), no port, no flakiness. Most rules live here. |
| Database | pytest + sqlite3, separate read-only connection | Checks what was stored, not what the code says it stored. |
| UI | Playwright (sync API) with page objects | Only for what needs a browser: rendering, escaping in the live DOM, double click, paging buttons. 9 tests, kept small on purpose. |
| Tooling | pytest | The recount tool has its own tests, fed fake reports that lie. |

The UI suite starts the app itself on a free local port in a background thread.
One command runs it.

## 4. Test data

Each test gets a fresh database. Data is created through the public API by a
small `Seed` helper, never by writing SQL, so setup goes through the same
validation as real use. Prices were chosen to hit every fraction of a penny of
VAT (.2, .4, .6, .8 and whole).

## 5. Entry and exit

- Entry: the build starts and `/api/health` names the build.
- Exit for a release: every API, DB and tools test passes on the candidate; the
  recount agrees with pytest's own summary; no open defect ranked 1 to 5.

## 6. What I deliberately do not test, and why

- **Load and concurrency.** The app uses one SQLite connection behind a lock,
  and serves requests one at a time against it. Real load testing would test
  the lock, not anything a small shop would see. Out of scope.
- **Authentication and users.** The app has none. That is a known gap of the
  app, not of the tests. In a real shop this would rank near the top.
- **Cross-browser.** Chromium only. The page uses plain HTML and standard
  JavaScript; a second engine would add run time for little new risk here.
- **Accessibility audit.** Not done. Labels and roles are in place, but I did
  not run an audit tool or a screen reader, so I make no claim.
- **Payments, stock and email.** Not features of this app.
- **Very large data.** Paging was tested with 12 orders, which is enough to
  show off-by-one errors. I did not test 100,000 orders.

## 7. Defect guards

Each planted defect has named tests that fail on rc1 and pass on rc2. They are
tagged in code with `@pytest.mark.defect("Dn")`, and the tag is written into
the JUnit XML so the recount tool can list them. The map is in
[TEST-CASES.md](TEST-CASES.md) and in `PROOF.json`.
