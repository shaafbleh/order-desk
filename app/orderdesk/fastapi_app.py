"""Order Desk on FastAPI (ASGI), 13 Nov 2026.

The same handlers as the WSGI app (app.OrderDesk: business rules and SQL, framework-free since the Req refactor), served
by FastAPI routes with typed path parameters (`{cid:int}`: a non-number is no route, as before), one dispatch under the
store lock, and the same error contract: JSON 404 "not_found" for an unknown route, 405 with an Allow header that lists
every method the path takes, 413/415/400/422/409 from the handlers. FastAPI also publishes the API's OpenAPI schema at
/api/openapi.json. Proof: tests/api, tests/db and tests/tools pass with ORDERDESK_SERVER=fastapi on the fixed build, and
the faulty build fails exactly the guards PROOF.json lists (ci.sh, step 3 and 4).
"""
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Match

from .app import MAX_BODY, ApiError, OrderDesk, Req


def fastapi_for(desk: OrderDesk) -> FastAPI:
    api = FastAPI(title="Order Desk", version=desk.build, openapi_url="/api/openapi.json", docs_url=None, redoc_url=None)

    async def req_of(request: Request) -> Req:
        try:
            length = int(request.headers.get("content-length") or 0)
        except ValueError:
            length = 0
        body = await request.body() if 0 < length <= MAX_BODY else b""
        return Req(request.headers.get("content-type"), length, body, request.url.query, dict(request.headers))

    def respond(status: int, body, headers) -> Response:
        if isinstance(body, str):
            return HTMLResponse(body, status_code=status, headers=dict(headers))
        return JSONResponse(body, status_code=status, headers=dict(headers))

    async def run(request: Request, handler, *args) -> Response:
        return respond(*desk.dispatch(handler, await req_of(request), list(args)))

    @api.get("/", include_in_schema=False)
    async def index(request: Request) -> Response:
        return await run(request, desk.index)

    @api.get("/api/health")
    async def health(request: Request) -> Response:
        return await run(request, desk.health)

    @api.get("/api/customers")
    async def list_customers(request: Request) -> Response:
        return await run(request, desk.list_customers)

    @api.post("/api/customers", status_code=201)
    async def create_customer(request: Request) -> Response:
        return await run(request, desk.create_customer)

    @api.get("/api/customers/{cid:int}")
    async def get_customer(request: Request, cid: int) -> Response:
        return await run(request, desk.get_customer, cid)

    @api.get("/api/products")
    async def list_products(request: Request) -> Response:
        return await run(request, desk.list_products)

    @api.post("/api/products", status_code=201)
    async def create_product(request: Request) -> Response:
        return await run(request, desk.create_product)

    @api.patch("/api/products/{pid:int}")
    async def update_product(request: Request, pid: int) -> Response:
        return await run(request, desk.update_product, pid)

    @api.get("/api/orders")
    async def list_orders(request: Request) -> Response:
        return await run(request, desk.list_orders)

    @api.post("/api/orders", status_code=201)
    async def create_order(request: Request) -> Response:
        return await run(request, desk.create_order)

    @api.get("/api/orders/{oid:int}")
    async def get_order(request: Request, oid: int) -> Response:
        return await run(request, desk.get_order, oid)

    @api.post("/api/orders/{oid:int}/status")
    async def change_status(request: Request, oid: int) -> Response:
        return await run(request, desk.change_status, oid)

    @api.exception_handler(StarletteHTTPException)
    async def routing_error(request: Request, exc: StarletteHTTPException) -> Response:
        """No route, or a route without this method: the contract's JSON errors, with every allowed method on a 405."""
        if exc.status_code == 405:
            allowed = sorted({m for r in api.router.routes if r.matches(request.scope)[0] != Match.NONE
                              for m in (getattr(r, "methods", None) or ())} - {"HEAD"})
            err = ApiError(405, "method_not_allowed", f"{request.method} is not allowed here", headers=[("Allow", ", ".join(allowed))])
        elif exc.status_code == 404:
            err = ApiError(404, "not_found", f"no route for {request.url.path}")
        else:
            err = ApiError(exc.status_code, "http_error", str(exc.detail))
        return respond(*OrderDesk.error(err))

    return api
