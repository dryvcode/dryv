"""The entry point: it assembles the parts into two applications.

Dryv runs this file, captures everything that was declared and compiles it into one
contract. Each application below selects the operations it serves, and is generated
into its own folder.
"""

# The authoring entry point.
from dryv.author import dryv
from dryv.author.access import StoreAccess

# Operations of the catalogue.
from catalog.operations import AddProduct, GetProduct, ListProducts, catalog

# The safe "who am I" operation.
from customers.operations import GetMyProfile, customers

# Operations of orders.
from orders.operations import (
    ListMyOrders,
    ListOrders,
    PlaceOrder,
    RecordOrder,
    ReserveStock,
    ShipOrder,
    orders,
)

# Declarations that no application serves over HTTP.
from orders.workflows import (
    Fulfilment,
    NotifyCustomer,
    NotifyWarehouse,
    ReportUnshippedOrders,
)

# The shared values.
from shared.values import shared


# The logical databases of the shop. A name only: where it really lives is decided by
# the application (app/database.py uses one SQLite file).
class Databases(dryv.Stores):
    # The one database. `execution_namespace` is where a workflow runner would keep its
    # state; it is needed to declare that an application runs workflows.
    main = dryv.Store("main", execution_namespace="store_execution")


# The first application: what customers use. Routes start with /shop.
shop = (
    dryv.App("shop")
    # Its routes are all below /shop.
    .facets(dryv.AppFacets(http=dryv.HttpScope("/shop")))
    # The namespaces whose declarations it may use.
    .groups(shared, catalog, customers, orders)
    # The databases it knows about.
    .stores(Databases, default=Databases.main)
    # It reads and writes the main one.
    .access(StoreAccess(Databases.main, read=True, write=True))
    # The operations it serves. Only these get routes and client functions here.
    .provides(
        ListProducts,
        GetProduct,
        GetMyProfile,
        PlaceOrder,
        ListMyOrders,
        # The transaction's steps belong to the shop too (they have no routes).
        ReserveStock,
        RecordOrder,
    )
)

# The second application: the staff back office. Routes start with /office.
office = (
    dryv.App("office")
    # Its routes are all below /office.
    .facets(dryv.AppFacets(http=dryv.HttpScope("/office")))
    # It shares the same namespaces, so it shares schemas.
    .groups(shared, catalog, customers, orders)
    # And the same database.
    .stores(Databases, default=Databases.main)
    # It reads and writes it.
    .access(StoreAccess(Databases.main, read=True, write=True))
    # Only staff operations, plus "who am I" so the page can sign staff in, and the
    # background work (declaration only).
    .provides(
        AddProduct,
        ListOrders,
        ShipOrder,
        NotifyWarehouse,
        NotifyCustomer,
        ReportUnshippedOrders,
    )
    # The workflow the back office would run (declaration only).
    .execution(Databases.main, Fulfilment)
)

# One project holding both applications. Dryv looks for this name.
project = dryv.Project("store").stores(Databases).apps(shop, office)
