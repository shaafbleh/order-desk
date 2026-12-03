"use strict";
// Order Desk front end in strict TypeScript (13 Nov 2026: migrated from the page's inline JavaScript, behaviour unchanged).
// tsc compiles it to orderdesk.js (see tsconfig.json: strict, noUncheckedIndexedAccess, exactOptionalPropertyTypes);
// page.py inlines that file into the page, so the Python app still runs without Node. The 9 Playwright browser tests in
// tests/ui are the behavioural proof: they pass unchanged on the fixed build and fail the same 5 guards on the faulty one.
const PER_PAGE = 10;
const NEXT_ACTIONS = { new: ["paid", "cancelled"], paid: ["shipped", "cancelled"], shipped: [], cancelled: [] };
const LABELS = { paid: "Mark paid", shipped: "Mark shipped", cancelled: "Cancel" };
let currentPage = 1;
let formKey = newKey();
/** The element with this id, of the expected kind; a missing or wrong element is a bug, said plainly. */
function el(id, kind) {
    const node = document.getElementById(id);
    if (!(node instanceof kind))
        throw new Error(`#${id} is missing or of the wrong kind`);
    return node;
}
function newKey() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function")
        return crypto.randomUUID();
    return "k" + Date.now().toString(36) + Math.random().toString(36).slice(2);
}
function money(pence) {
    return "£" + (pence / 100).toFixed(2);
}
function say(text, isError) {
    const box = el("message", HTMLDivElement);
    box.textContent = text;
    box.className = isError ? "error" : "";
}
function cell(text, cls) {
    const td = document.createElement("td");
    td.textContent = text;
    if (cls)
        td.className = cls;
    return td;
}
function isApiError(value) {
    return typeof value === "object" && value !== null && "error" in value;
}
function errorText(value) {
    return isApiError(value) ? value.error.message : "Unexpected reply from the server";
}
async function loadOrders() {
    const res = await fetch(`/api/orders?page=${currentPage}&per_page=${PER_PAGE}`);
    const data = (await res.json());
    const body = el("orders", HTMLTableSectionElement);
    body.replaceChildren();
    for (const order of data.items) {
        const tr = document.createElement("tr");
        tr.dataset["testid"] = "order-row";
        tr.dataset["orderId"] = String(order.id);
        const status = cell(order.status);
        status.dataset["testid"] = "status";
        const total = cell(money(order.total_pence), "money");
        total.dataset["testid"] = "total";
        tr.append(cell("#" + order.id), cell(order.customer_name), status, total);
        const actions = document.createElement("td");
        for (const next of NEXT_ACTIONS[order.status] ?? []) {
            const b = document.createElement("button");
            b.type = "button";
            b.textContent = LABELS[next];
            b.dataset["action"] = next;
            b.addEventListener("click", () => { void changeStatus(order.id, next); });
            actions.append(b);
        }
        tr.append(actions);
        body.append(tr);
    }
    el("page-info", HTMLSpanElement).textContent = `Page ${data.page} of ${data.pages} (${data.total} orders)`;
    el("prev", HTMLButtonElement).disabled = data.page <= 1;
    el("next", HTMLButtonElement).disabled = !data.has_next;
}
async function changeStatus(id, status) {
    const res = await fetch(`/api/orders/${id}/status`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status })
    });
    const data = await res.json();
    if (res.ok && typeof data === "object" && data !== null && "status" in data)
        say(`Order #${id} is now ${String(data.status)}`, false);
    else
        say(errorText(data), true);
    await loadOrders();
}
async function submitOrder() {
    const lines = [...document.querySelectorAll("#lines .line")].map((line) => ({
        product_id: Number(line.querySelector(".line-product")?.value),
        quantity: Number(line.querySelector(".line-qty")?.value),
    }));
    const payload = { customer_id: Number(el("customer", HTMLSelectElement).value), lines };
    const res = await fetch("/api/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": formKey },
        body: JSON.stringify(payload),
    });
    const data = (await res.json());
    if (res.status === 201 && !isApiError(data))
        say(`Order #${data.id} created, total ${money(data.total_pence)}`, false);
    else if (res.status === 200 && !isApiError(data))
        say(`Order #${data.id} was already created`, false);
    else
        say(errorText(data), true);
    if (res.ok) {
        currentPage = 1;
        await loadOrders();
    }
}
el("order-form", HTMLFormElement).addEventListener("submit", (event) => { event.preventDefault(); void submitOrder(); });
// The same form contents keep the same key, so a double click is one order. Any change to the form starts a new key.
el("order-form", HTMLFormElement).addEventListener("input", () => { formKey = newKey(); });
el("add-line", HTMLButtonElement).addEventListener("click", () => {
    const first = document.querySelector("#lines .line");
    if (!first)
        return;
    const copy = first.cloneNode(true);
    const qty = copy.querySelector(".line-qty");
    if (qty)
        qty.value = "1";
    el("lines", HTMLDivElement).append(copy);
    formKey = newKey();
});
el("prev", HTMLButtonElement).addEventListener("click", () => { currentPage -= 1; void loadOrders(); });
el("next", HTMLButtonElement).addEventListener("click", () => { currentPage += 1; void loadOrders(); });
void loadOrders();
