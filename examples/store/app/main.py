"""Wires both generated applications, the hand-written services and the web page."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

# One router factory per feature, from each application's own generated package.
from _generated.office.api.routers import (
    build_catalog_inventory_router,
    build_orders_fulfilment_router,
)
from _generated.shop.api.routers import (
    build_catalog_browse_router,
    build_customers_account_router,
    build_orders_checkout_router,
)
from app.auth import DemoAuthorization
from app.database import Database
from app.services.catalog import Browse, Inventory
from app.services.customers import Account
from app.services.orders import Checkout, Fulfilment

ROOT = Path(__file__).parents[1]


def create_app(database_path: Path) -> FastAPI:
    database = Database(database_path)
    database.prepare()
    # The hook the contract requires: protected routes will not build without it.
    authorize = DemoAuthorization(database)

    app = FastAPI(title="Dryv example: store")
    # The shop application: /shop/...
    app.include_router(build_catalog_browse_router(Browse(database)))
    app.include_router(build_customers_account_router(Account(database), authorize))
    app.include_router(build_orders_checkout_router(Checkout(database), authorize))
    # The back office application: /office/...
    app.include_router(build_catalog_inventory_router(Inventory(database), authorize))
    app.include_router(build_orders_fulfilment_router(Fulfilment(database), authorize))

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        return FileResponse(ROOT / "web/index.html")

    @app.get("/main.js", include_in_schema=False)
    def script() -> FileResponse:
        # Built from web/main.ts by `bun run example`.
        return FileResponse(
            ROOT / "_generated/static/main.js", media_type="text/javascript"
        )

    return app


app = create_app(Path(os.environ.get("STORE_DATABASE", ROOT / "data/store.db")))
