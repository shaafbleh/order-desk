# Test cases: Order Desk

46 automated cases and 3 manual ones. "Automated by" names the test function;
a parametrised test runs once per value, which is why pytest counts more tests
than there are rows here. "Guards" names the planted rc1 defect a case is the
named check for (see [the bug reports](bug-reports/)).

Prices are in pence. VAT rule: 20% of the order subtotal, to the nearest penny.

## API: contract and errors

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-01 | Health | Health names the build | GET /api/health | 200, `{"status":"ok","build":"rc2"}` | api/test_contract.py::test_health_reports_build | |
| TC-02 | Routing | Unknown route and wrong method | GET /api/nothing-here; DELETE /api/orders | 404 JSON error; 405 with `Allow: GET, POST` | test_unknown_route_is_json_404, test_wrong_method_is_405_with_allow_header | |
| TC-03 | Request format | Bad bodies are refused clearly | POST broken JSON; a JSON array; a form-encoded body | 400 bad_json; 400; 415 | test_body_that_is_not_json_is_400, test_json_array_body_is_400, test_form_encoded_body_is_415 | |
| TC-04 | Request format | Oversized body | POST a 70 KB customer name | 413 | test_oversized_body_is_413 | |

## API: customers and products

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-05 | Customers | Create and fetch a customer | POST `"  Ada Lovelace "`, `Ada@Example.com`; GET the Location | 201; name trimmed; email lower-case; GET returns the same body. Unknown id gives 404 | test_create_customer_returns_201_and_location, test_unknown_customer_is_404 | |
| TC-06 | Customers | Validation names the field | POST without name; blank name; bad email; 101-char name; duplicate email in other case | 422 with `field` set; duplicate gives 409 | test_customer_validation_names_the_field (4 values), test_duplicate_customer_email_is_409 | |
| TC-07 | Products | Price is positive whole pence | POST price 0, -100, 9.99, "999", true, null | 422 on `unit_price_pence` each time | test_product_price_must_be_positive_whole_pence (6 values) | |
| TC-08 | Products | SKU is unique, any case | Create MUG-01, then mug-01 | 409 | test_duplicate_sku_is_409 | |
| TC-09 | Products | Price change keeps past orders | Order 2 x 1000p; PATCH price to 1500p; GET the order | Order line still 1000p; total still 2400p | test_price_change_does_not_rewrite_past_orders | |

## API: orders and money

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-10 | Totals | One line | 3 x 1000p | Subtotal 3000, VAT 600, total 3600, status new, Location header | test_single_line_order_totals | |
| TC-11 | Totals | Several lines | 2 x 1000p + 1 x 500p | Line totals 2000 and 500; 2500 / 500 / 3000 | test_multi_line_order_totals | |
| TC-12 | VAT | Rounded to the nearest penny, on the subtotal | 1 x 999p; 1 x 2p and 1 x 3p; 3 lines of 333p | VAT 200 (total 1199); 0 and 1; VAT 200 on 999 | test_vat_is_rounded_to_nearest_penny_on_the_subtotal, test_vat_rounds_down_below_and_up_above_half_a_penny, test_vat_over_many_lines_is_worked_out_once_on_the_subtotal | D1 |
| TC-13 | Validation | Unknown customer or product | Order for customer 999; order with a bad second line | 422 naming `customer_id` or `lines[1].product_id`; no order saved | test_unknown_customer_is_rejected, test_unknown_product_is_rejected_and_nothing_is_saved | |
| TC-14 | Validation | Lines list shape | lines = [], null, a string, 51 items | 422 on `lines` | test_lines_must_be_a_list_of_1_to_50 (4 values) | |
| TC-15 | Validation | Quantity range | quantity 0, -1, 1000 | 422 on `lines[0].quantity` | test_quantity_outside_1_to_999_is_rejected (3 values) | D3 |
| TC-16 | Validation | Quantity type | quantity "2", 1.5, true, null | 422 on `lines[0].quantity` | test_quantity_must_be_a_whole_number (4 values) | |
| TC-17 | Orders | Unknown order | GET /api/orders/12345 | 404 | test_unknown_order_is_404 | |

## API: status flow

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-18 | Status | Happy path | new -> paid -> shipped | 200 each time; GET shows shipped | test_happy_path_new_paid_shipped | |
| TC-19 | Status | Cancel before shipping | new -> cancelled; new -> paid -> cancelled | 200; final status cancelled | test_cancel_is_allowed_before_shipping (2 paths) | |
| TC-20 | Status | Illegal moves refused | shipped -> cancelled; new -> shipped; new -> new; paid -> new; cancelled -> paid; cancelled -> cancelled | 409 illegal_transition; status unchanged | test_shipped_order_cannot_be_cancelled, test_other_illegal_transitions_are_409 (5 paths) | D4 (shipped -> cancelled) |
| TC-21 | Status | Bad status requests | status "refunded"; order 999 | 422 on `status`; 404 | test_unknown_status_is_422, test_status_of_missing_order_is_404 | |

## API: paging

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-22 | Paging | Every order exactly once | 12 orders; walk pages of 5 until has_next is false | 3 pages; 12 distinct ids; page 1 holds 5; total 12, pages 3 | test_walking_all_pages_returns_every_order_exactly_once, test_page_never_holds_more_than_per_page | D2 |
| TC-23 | Paging | Order and the end | List 12 orders; ask for page 9 | Newest first; page 9 is empty with total 12, not an error | test_list_is_newest_first, test_page_past_the_end_is_empty_not_an_error | |
| TC-24 | Paging | Bad parameters | page=0, -1, abc; per_page=0, 101 | 422 | test_bad_paging_parameters_are_422 (5 values) | |

## API: double submit and the page

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-25 | Idempotency | Same key, one order | POST the same order twice with `Idempotency-Key: form-7f3a`; then the same key with quantity 5 | 201 then 200 with `Idempotent-Replay: true` and the same id; reused key with a new body gives 409; 1 order in total | test_same_key_twice_makes_one_order, test_same_key_with_a_different_order_is_409 | D5 |
| TC-26 | Idempotency | No key, no blocking | POST the same order twice without a key | Two orders | test_without_a_key_two_posts_are_two_orders | |
| TC-27 | Page | Names are text, not markup | Create customer `<img src=x onerror="window.__pwned=1">Ada` and product `<b>Mug</b>`; GET / | 200 text/html naming the build; raw markup absent; escaped form present | test_page_is_served_as_html, test_customer_name_is_escaped_in_the_page, test_product_name_is_escaped_in_the_page | D6 (customer) |

## Database

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-28 | Foreign keys | Enforced on the app's connection | Read `PRAGMA foreign_keys`; insert an order line for order 9999 | 1; IntegrityError FOREIGN KEY | db/test_integrity.py::test_app_connection_enforces_foreign_keys, test_orphan_order_line_is_refused | |
| TC-29 | Integrity | Clean after a real workload | Build 10 orders through the API; run integrity_check and foreign_key_check; try status 'lost' in SQL | "ok"; no rows; IntegrityError CHECK | test_no_foreign_key_or_integrity_problems_after_workload, test_unknown_status_cannot_be_stored | |
| TC-30 | Money | Independent recount | Recompute every order's subtotal, VAT and total in SQL from the lines | Recount = stored = API, for every order | test_independent_recount_matches_stored_and_reported_totals | D1 |
| TC-31 | Money | Line totals | Check every line in the table | line_total = quantity x unit_price | test_line_totals_are_quantity_times_price | |
| TC-32 | Storage | No bad quantity stored | POST quantity 0 and -3, then read the table | No line with quantity < 1; no order total <= 0 | test_no_line_with_quantity_below_one_is_ever_stored | D3 |
| TC-33 | Storage | Double submit leaves one row | POST twice with key dbl-click-1; read the table | 1 order row, holding that key | test_a_double_submit_leaves_one_order_row | D5 |

## UI (Playwright, Chromium)

Run in real Chromium on 10 November 2026: rc2 9 passed; rc1 4 passed, 5 failed, all five of them
defect guards (TC-36, TC-39, TC-40, TC-41, TC-42). D4 has no UI guard, because
the page never offers Cancel on a shipped order.

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-34 | Page | Loads empty | Open the page | Build label shown; 0 rows; "Page 1 of 1 (0 orders)" | ui/test_ui.py::test_page_loads_with_build_and_empty_list | |
| TC-35 | Create | Order appears in the list | Pick Grace Hopper, Loose tea x 2, Create | Message "Order #n created, total £15.60"; one row, status new | test_create_order_shows_it_in_the_list | |
| TC-36 | Money | Total on screen | Enamel mug (999p) x 1 | Row shows £11.99 | test_total_on_screen_uses_rounded_vat | D1 |
| TC-37 | Status | Buttons follow the flow | Mark paid, then Mark shipped | Buttons change; a shipped row has no buttons | test_status_buttons_follow_the_flow | |
| TC-38 | Status | Cancel a new order | Press Cancel | Status cancelled; message names the order | test_cancel_a_new_order | |
| TC-39 | Validation | Quantity 0 | Enter 0, Create | Red message from the server; no order saved | test_quantity_zero_shows_an_error_and_saves_nothing | D3 |
| TC-40 | Security | HTML in a name | Customer `<img src=x onerror="window.__pwned=1">Ada`, with an order | Name shown as typed in list, table and picker; no img element; `window.__pwned` unset | test_customer_name_with_html_is_shown_as_text | D6 |
| TC-41 | Double submit | Real double click | Fill the form, double-click Create | Exactly 2 requests sent, answered 201 and 200; 1 order after reload | test_double_click_on_create_makes_one_order | D5 |
| TC-42 | Paging | Next page | 12 orders; read page 1; Next | 10 then 2 rows; no id on both; Next disabled at the end | test_paging_shows_every_order_once | D2 |

## Tooling

| ID | Area | Title | Steps | Expected | Automated by | Guards |
|---|---|---|---|---|---|---|
| TC-43 | Recount | Honest report agrees | Feed a JUnit file with 1 pass, 1 failure, 1 error, 1 skip | Counts 1 / 2 / 1; agrees; exit 0 | tools/test_recount.py::test_honest_report_agrees_and_exits_0 | |
| TC-44 | Recount | Lying summary is caught | Header claims 6 tests, 0 failures; or pytest line says "4 passed" | Disagrees; exit 1 | test_header_that_overstates_passes_is_caught, test_pytest_line_that_disagrees_is_caught | |
| TC-45 | Recount | Empty run is not green | 0 test cases; a broken file | Exit 2 | test_zero_tests_or_broken_file_exits_2 (2 values) | |
| TC-46 | Recount | Hostile report is refused unread | A report that declares a document type with entities (the shape of an entity bomb or an external-entity read), as UTF-8 and as UTF-16 | Refused before anything is expanded; exit 2; the HTML report refuses it too | test_report_that_declares_a_doctype_or_entities_is_refused | |

## Manual cases

| ID | Area | Title | Steps | Expected | Status |
|---|---|---|---|---|---|
| TC-M1 | Usability | Keyboard only | Tab through the form, choose with arrow keys, Enter to create | Every control reachable; focus visible | Not run yet |
| TC-M2 | Layout | Phone width | Open the page at 400 px wide | No sideways scrolling of the form; table readable | Not run yet |
| TC-M3 | Exploratory | Request contract edges on rc2 | See [EXPLORATORY-NOTES.md](EXPLORATORY-NOTES.md) | Notes and findings logged | Run, through the API client |
