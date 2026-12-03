# Order Desk

[![ci](https://github.com/shaafbleh/order-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/shaafbleh/order-desk/actions/workflows/ci.yml)
[![tests](https://github.com/shaafbleh/order-desk/actions/workflows/tests.yml/badge.svg)](https://github.com/shaafbleh/order-desk/actions/workflows/tests.yml)

Order Desk is a small order-management web app that I built as a test target,
with two release candidates: **rc1** carries six defects I planted on purpose,
and **rc2** fixes them. The point of this repository is the testing: a
risk-based strategy, test cases, six bug reports, API, database and browser
suites, and a tool that recounts every test result itself.

**What CI proves on every push** ([ci.yml](.github/workflows/ci.yml), the same steps as [ci.sh](ci.sh)):

1. Both front ends type-check in strict TypeScript with 0 errors.
2. The committed builds are exactly what their sources compile to now.
3. The fixed build (rc2) passes all 91 tests: API, database, tools, and a real Chromium browser under both front ends.
4. The faulty build (rc1) fails **exactly** its 20 planted-defect guards, no more and no fewer, under both front ends.
5. A FastAPI server over the same core passes the same 81 API, database and tools tests, and its faulty build fails exactly the 15 server-side guards.

This is a self-initiated portfolio project. It is not client work, and the
defects were planted, not found in a live system.

## Run it

You need Python 3.12.

```bash
python -m pip install pytest httpx playwright
python tools/run_suites.py             # api, db and tools suites on rc1 and rc2, recounted
cd app && python -m orderdesk          # the app on http://127.0.0.1:8000 (Ctrl+C to stop)
```

`ORDERDESK_BUILD=rc1` before the last command serves the build with the
planted defects. The app keeps its data in memory unless `ORDERDESK_DB` names a
SQLite file. `ORDERDESK_UI=react` serves the React front end, and
`ORDERDESK_SERVER=fastapi` runs the suites against the FastAPI server.

The browser suite needs Chromium, so it has one more step:

```bash
python -m playwright install chromium
ORDERDESK_BUILD=rc2 python -m pytest tests/ui
```

It starts the app by itself on a free local port. Add `HEADED=1` to watch.

The whole CI gate runs locally with `./ci.sh`. It also needs TypeScript 7
(`tsc`), `npm ci` in `app/orderdesk/web-react`, and a FastAPI environment; the
script says how to make one if it is missing.

## What the app does

A JSON API for customers, products and orders, and one HTML page that uses it.
Prices are whole pence. VAT is 20% of the order subtotal, rounded to the
nearest penny. An order moves `new -> paid -> shipped`, and can be cancelled
only before it ships. The order list is paged. Bad input gets a clear 4xx
answer that names the field. A repeated create with the same
`Idempotency-Key` gives back the first order instead of making a second one.

The core is about 600 lines of standard-library Python (`wsgiref`, `sqlite3`,
`json`) in `app/orderdesk/`. The page script is strict TypeScript, a second
front end is written in React 19, and `fastapi_app.py` serves the same core
through FastAPI.

## What I test, and why

I started from one question: what would hurt a small shop most? Wrong money
first, then bad data stored for good, then orders made twice, then illegal
status changes, then script injection, then lists that hide orders. The full
ranking, and what I chose not to test, is in
[qa/TEST-STRATEGY.md](qa/TEST-STRATEGY.md).

| Suite | Tests | What it checks |
|---|---|---|
| `tests/api` | 67 | Every rule in the API, in-process through `httpx.WSGITransport` (no network, no port) |
| `tests/db` | 8 | What SQLite actually holds, read through a separate read-only connection, including the independent recount |
| `tests/ui` | 10 | Playwright, page objects: rendering, live-DOM escaping, a real double click, paging |
| `tests/tools` | 6 | The recount tool itself, fed reports that lie, and one hostile report it must refuse to read |

Counts are pytest test items, so a parametrised test counts once per value.
The written cases behind them are in [qa/TEST-CASES.md](qa/TEST-CASES.md),
with 3 manual cases.

## Results

**On GitHub, every push.** The [ci workflow](https://github.com/shaafbleh/order-desk/actions/workflows/ci.yml)
runs everything listed at the top on a fresh Ubuntu machine. The
[tests workflow](https://github.com/shaafbleh/order-desk/actions/workflows/tests.yml)
runs the four suites on rc2, recounts each run from its JUnit XML, and
attaches the HTML reports to the run as `test-reports`.

**The first recorded run, 10 November 2026** (Python 3.12.14, SQLite 3.53.1).
Every count below comes from `tools/recount.py`, not from pytest's summary line.

| Build | API suite | DB suite | Tools suite | UI suite |
|---|---|---|---|---|
| rc1 | 55 passed, **12 failed** | 5 passed, **3 failed** | not run on rc1 (does not depend on the build) | 4 passed, **5 failed** |
| rc2 | 67 passed, 0 failed | 8 passed, 0 failed | 6 passed, 0 failed | 9 passed, 0 failed |

On rc1 the 15 API and DB failures are exactly the 15 tests tagged as defect
guards, and no others. The 5 UI failures on rc1 are all defect guards too: D1
(total on screen), D2 (paging), D3 (quantity 0), D5 (double click) and D6 (HTML
in a name). [PROOF.json](PROOF.json) is that run's record: the exact commands,
the counts, the defect map, and the sha256 of every key file as it was that
day. The JUnit XML and an HTML report for each run are in [reports/](reports/).
The browser suite has had 10 tests since the React front end added one.

## Three front ends, one test suite

The tests came first and were not weakened. Each rebuild had to pass the
existing suites unchanged, and the faulty build had to fail exactly its guards.

| Rebuild | What | How it is held to the tests |
|---|---|---|
| Strict TypeScript | the page script as `web/orderdesk.ts`; `tsc` with `strict`, `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes` | 0 type errors; the compiled file is checked against its source; browser results identical before and after, on both builds |
| React 19 + TypeScript | `web-react/src/main.tsx`, bundled by esbuild; `ORDERDESK_UI=react` | 0 type errors; the bundle is checked against its source; 10 of 10 browser tests on rc2; exactly the 20 guards on rc1 |
| FastAPI | `fastapi_app.py`: typed routes over the shared, framework-free core; JSON 404 and 405 (with `Allow`) as the contract requires; OpenAPI at `/api/openapi.json` | 81 of 81 API, database and tools tests on rc2; exactly the 15 server-side guards on rc1 |

**The refactor behind FastAPI.** The handlers used to read the WSGI `environ`.
They now take a small `Req` object (content type, length, body, query,
headers), and one `dispatch` runs a handler under the store lock and turns
errors into the contract's JSON. The WSGI server and FastAPI both call it.

**One test changed, said plainly.** The React page carries product names as
escaped JSON in its data block, not as escaped HTML.
`tests/api/test_page.py::test_product_name_is_escaped_in_the_page` kept its
rule that the raw markup never appears, and now accepts each front end's safe
encoding. A new browser test, `test_product_name_with_html_is_shown_as_text`,
checks that the name shows as text under both front ends.

## The six bug reports

Each has severity and priority with the reasoning, the environment, steps,
expected and actual results with real captured output from rc1, the impact on
a shop owner, the suspected cause down to the function, and the tests that
verify the fix.

| Report | Defect | Severity / priority | Caught on rc1 by |
|---|---|---|---|
| [BUG-001](qa/bug-reports/BUG-001.md) | VAT cut down instead of rounded: 999p gives 199p VAT, not 200p | High / P1 | 3 API tests + the DB recount + 1 UI test |
| [BUG-002](qa/bug-reports/BUG-002.md) | Paging repeats the last order of each page | Medium / P2 | 2 API tests + 1 UI test |
| [BUG-003](qa/bug-reports/BUG-003.md) | Quantity 0 or negative accepted: an order of minus £23.97 | High / P1 | 3 API tests + 1 DB test + 1 UI test |
| [BUG-004](qa/bug-reports/BUG-004.md) | A shipped order can be cancelled | High / P2 | 1 API test (no UI guard: the page hides Cancel on shipped orders) |
| [BUG-005](qa/bug-reports/BUG-005.md) | Double submit makes two orders; Idempotency-Key ignored | High / P1 | 2 API tests + 1 DB test + 1 UI test |
| [BUG-006](qa/bug-reports/BUG-006.md) | Customer name put into the page as raw HTML | Critical / P1 | 1 API test + 1 UI test |

Five of the six defects also have a UI guard, and all five fail on rc1 and
pass on rc2 in Chromium. D4 has none: the page never offers Cancel on a
shipped order, so only the API can reach that defect. In the code, each planted
defect sits in a branch marked `PLANTED DEFECT Dn (rc1 only)`, so nothing is
hidden.

The rc1 output in the reports comes from
[qa/sessions/reproduce_bugs.py](qa/sessions/reproduce_bugs.py), which runs the
same steps on rc1 and rc2. Its output is saved in
[qa/sessions/repro-output.txt](qa/sessions/repro-output.txt).

I also ran an exploratory session on rc2 through the API client. It turned up
one small finding (a loose Content-Type check) and four observations, none
fixed yet. See [qa/EXPLORATORY-NOTES.md](qa/EXPLORATORY-NOTES.md).

## Checked before delivery: the independent recount

I do not trust a green tick with nothing behind it. So two things in this
project count again instead of believing a summary.

**Money is recounted in SQL.** The DB suite works out every order's subtotal,
VAT and total again from the order lines with one SQL query, with no app code
involved. The recount must equal what is stored and what the API reports. On
rc1 it does not, which is how the DB suite catches BUG-001 on its own.

**Test results are recounted from the XML.** `tools/recount.py` reads the
JUnit XML that pytest writes and counts every test case itself. It then
compares its count with the totals in the XML header and with the line pytest
printed. It exits 1 if any of them disagree, and 2 if no tests ran at all.
A report that declares a document type or entities is refused before it is
read (that is how an entity bomb or an external-entity read gets in), and the
CI workflows pin each action to a full commit id instead of a tag. Its own
tests feed it reports that lie, to show it catches them. Real output for the
rc1 API run:

```
recount of reports/rc1-api.xml
  testcases read : 67
  passed 55, failed 12, skipped 0
  junit header   : total 67, passed 55, failed 12, skipped 0
  pytest printed : 12 failed, 55 passed in 0.23s
  D1: 3 guard test(s), 3 failed, 0 passed, 0 skipped
  D2: 2 guard test(s), 2 failed, 0 passed, 0 skipped
  D3: 3 guard test(s), 3 failed, 0 passed, 0 skipped
  D4: 1 guard test(s), 1 failed, 0 passed, 0 skipped
  D5: 2 guard test(s), 2 failed, 0 passed, 0 skipped
  D6: 1 guard test(s), 1 failed, 0 passed, 0 skipped
  RESULT: counts agree
```

`tools/report.py` turns the same XML into a single HTML page, and takes its
numbers from the recount, not from the header.

## How long the suites take

As pytest reported them in the runs recorded in `PROOF.json`: API suite 0.21 s
on rc2 (0.23 s on rc1), DB suite 0.09 s on both builds, tools suite 0.02 s.
With Python start-up, each of those commands finished in under 0.4 s. The UI
suite took 6.55 s on rc2 and 20.35 s on rc1: rc1 is slower because three of
its failing checks wait out Playwright's 5-second timeout before they fail.

## Retrospective

**What went well.** Testing money in three places (the API, the stored row, and
a separate recount) gave the clearest signal. The recount caught the VAT defect
without knowing anything about how the app computes VAT. In a real browser the
UI suite passes on rc2, and on rc1 it fails only on defect guards.

**What the browser run showed that the API could not.** On rc1 the name with
HTML in it became a real element in the page, so the literal text was missing
from the customer list. The double click really sent two requests, and both
got 201.

**What I would change.** The DB checks open SQLite directly. With a server
database I would run the same recount against a read replica. I would also
add a CHECK constraint on quantity, so the database refuses bad lines even if
the API check is lost again.

**What I would test next.**

1. Two requests with the same Idempotency-Key at the same moment. The app
   serves one request at a time today, so I could not make them race.
2. The same suites against PostgreSQL.
3. The manual cases TC-M1 (keyboard only) and TC-M2 (phone width).
4. The exploratory findings: tighten the Content-Type check, and ask the shop
   owner about an upper limit on an order total.

**What this does not cover.** No login or user roles, so no access-control
testing. No load testing. Chromium only. No accessibility audit. Paging was
tested with 12 orders, not with large data.

## Layout

```
app/orderdesk/        the app: store.py, app.py, page.py, server.py, fastapi_app.py
app/orderdesk/web/    the page script in strict TypeScript, and the compiled orderdesk.js
app/orderdesk/web-react/  the React 19 front end and its esbuild bundle
tests/api, db, ui     the suites; tests/ui/pages.py holds the page object
tests/tools           tests for the recount tool
tools/                recount.py, report.py, run_suites.py
qa/                   strategy, test cases, exploratory notes, bug reports, session scripts
reports/              JUnit XML, pytest output, recount JSON and HTML for the 10 November runs
PROOF.json            commands, counts, defect map and file hashes from the 10 November runs
ci.sh                 the CI gate, runnable on any machine
```

## Terms

Copyright 2026 Shaaf. You are welcome to read and run this code to judge my
work. For anything else, get in touch through [vorthryss.com](https://vorthryss.com/).
