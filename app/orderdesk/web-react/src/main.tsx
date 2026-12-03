// Order Desk front end in React 19 and strict TypeScript (13 Nov 2026). Same behaviour and the same page contract as the
// plain front end (web/orderdesk.ts): the ids, test ids and actions tests/ui drives. The server keeps rendering the heading
// and the customer list; React renders the order form, the message, the orders table and the pager from the data the
// server embeds in <script type="application/json" id="initial-data">.
import { StrictMode, useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";

type Status = "new" | "paid" | "shipped" | "cancelled";
type Action = Exclude<Status, "new">;
interface Customer { id: number; name: string }
interface Product { id: number; sku: string; name: string; unit_price_pence: number }
interface Order { id: number; customer_name: string; status: Status; total_pence: number }
interface OrderPage { items: Order[]; page: number; pages: number; total: number; has_next: boolean }
interface ApiError { error: { message: string } }
interface Line { key: number; productId: number; quantity: string }
interface Initial { customers: Customer[]; products: Product[] }

const PER_PAGE = 10;
const NEXT_ACTIONS: Record<Status, readonly Action[]> = { new: ["paid", "cancelled"], paid: ["shipped", "cancelled"], shipped: [], cancelled: [] };
const LABELS: Record<Action, string> = { paid: "Mark paid", shipped: "Mark shipped", cancelled: "Cancel" };

const money = (pence: number): string => "£" + (pence / 100).toFixed(2);
const isApiError = (v: unknown): v is ApiError => typeof v === "object" && v !== null && "error" in v;
const errorText = (v: unknown): string => (isApiError(v) ? v.error.message : "Unexpected reply from the server");
const newKey = (): string =>
  typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : "k" + Date.now().toString(36) + Math.random().toString(36).slice(2);

function OrderDesk({ customers, products }: Initial) {
  const firstProduct = products[0]?.id ?? 0;
  const [customerId, setCustomerId] = useState<number>(customers[0]?.id ?? 0);
  const [lines, setLines] = useState<Line[]>([{ key: 0, productId: firstProduct, quantity: "1" }]);
  const [message, setMessage] = useState<{ text: string; error: boolean }>({ text: "", error: false });
  const [page, setPage] = useState<OrderPage | null>(null);
  const [pageNo, setPageNo] = useState(1);
  // The same form contents keep the same key, so a double click is one order. Any change to the form starts a new key.
  const formKey = useRef<string>(newKey());
  const lineKeys = useRef(1);
  const touched = () => { formKey.current = newKey(); };

  const loadOrders = useCallback(async (n: number): Promise<void> => {
    const res = await fetch(`/api/orders?page=${n}&per_page=${PER_PAGE}`);
    setPage((await res.json()) as OrderPage);
  }, []);
  useEffect(() => { void loadOrders(pageNo); }, [loadOrders, pageNo]);

  const say = (text: string, error: boolean) => setMessage({ text, error });

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const payload = { customer_id: customerId, lines: lines.map((l) => ({ product_id: l.productId, quantity: Number(l.quantity) })) };
    const res = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": formKey.current },
      body: JSON.stringify(payload),
    });
    const data: unknown = await res.json();
    if (res.status === 201 && !isApiError(data)) say(`Order #${(data as Order).id} created, total ${money((data as Order).total_pence)}`, false);
    else if (res.status === 200 && !isApiError(data)) say(`Order #${(data as Order).id} was already created`, false);
    else say(errorText(data), true);
    if (res.ok) { if (pageNo === 1) await loadOrders(1); else setPageNo(1); }
  }

  async function changeStatus(id: number, status: Action): Promise<void> {
    const res = await fetch(`/api/orders/${id}/status`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) });
    const data: unknown = await res.json();
    if (res.ok && typeof data === "object" && data !== null && "status" in data) say(`Order #${id} is now ${String(data.status)}`, false);
    else say(errorText(data), true);
    await loadOrders(pageNo);
  }

  const setLine = (key: number, patch: Partial<Omit<Line, "key">>) => {
    setLines((all) => all.map((l) => (l.key === key ? { ...l, ...patch } : l)));
    touched();
  };

  return (
    <>
      <h2>New order</h2>
      <form id="order-form" noValidate onSubmit={(e) => { void submit(e); }}>
        <label>Customer{" "}
          <select id="customer" name="customer" value={customerId} onChange={(e) => { setCustomerId(Number(e.target.value)); touched(); }}>
            {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <div id="lines">
          {lines.map((l) => (
            <div className="line" key={l.key}>
              <select className="line-product" aria-label="Product" value={l.productId} onChange={(e) => setLine(l.key, { productId: Number(e.target.value) })}>
                {products.map((p) => <option key={p.id} value={p.id}>{`${p.name} (${p.sku}, ${money(p.unit_price_pence)})`}</option>)}
              </select>
              <input className="line-qty" type="number" aria-label="Quantity" value={l.quantity} onChange={(e) => setLine(l.key, { quantity: e.target.value })} />
            </div>
          ))}
        </div>
        <button type="button" id="add-line" onClick={() => { setLines((all) => [...all, { key: lineKeys.current++, productId: firstProduct, quantity: "1" }]); touched(); }}>Add line</button>
        {" "}<button type="submit" id="create">Create order</button>
      </form>
      <div id="message" role="status" data-testid="message" className={message.error ? "error" : ""}>{message.text}</div>

      <h2>Orders</h2>
      <table>
        <thead><tr><th>Order</th><th>Customer</th><th>Status</th><th>Total</th><th>Actions</th></tr></thead>
        <tbody id="orders">
          {(page?.items ?? []).map((o) => (
            <tr key={o.id} data-testid="order-row" data-order-id={o.id}>
              <td>{"#" + o.id}</td>
              <td>{o.customer_name}</td>
              <td data-testid="status">{o.status}</td>
              <td className="money" data-testid="total">{money(o.total_pence)}</td>
              <td>{(NEXT_ACTIONS[o.status] ?? []).map((next) => (
                <button key={next} type="button" data-action={next} onClick={() => { void changeStatus(o.id, next); }}>{LABELS[next]}</button>
              ))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="pager">
        <button type="button" id="prev" disabled={!page || page.page <= 1} onClick={() => setPageNo((n) => n - 1)}>Previous</button>
        <span id="page-info" data-testid="page-info">{page ? `Page ${page.page} of ${page.pages} (${page.total} orders)` : ""}</span>
        <button type="button" id="next" disabled={!page || !page.has_next} onClick={() => setPageNo((n) => n + 1)}>Next</button>
      </div>
    </>
  );
}

const initial = JSON.parse(document.getElementById("initial-data")?.textContent ?? "{}") as Initial;
const root = document.getElementById("app");
if (!root) throw new Error("#app is missing");
createRoot(root).render(<StrictMode><OrderDesk customers={initial.customers ?? []} products={initial.products ?? []} /></StrictMode>);
