"""Placing and shipping orders, including the transaction placing one must run in."""

# The authoring entry point.
from dryv.author import dryv

# HTTP helpers.
from dryv.author.http import Http, body, respond

# Declares operations and loose inputs.
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation

# Declares a field.
from dryv.author.schema import Field

# The building blocks of a transaction plan.
from dryv.author.transaction import Result, Transaction, result

# Access rules.
from customers.policies import Shopper, Staff

# The schemas involved.
from orders.schemas import NewOrder, Receipt, Shortage, orders

# The events declared in workflows.py.
from orders.workflows import OrderPlaced, OrderShipped

# The identifier type.
from shared.values import Id

# The shopper's side: `OrdersCheckoutService`.
checkout = orders.feature("Checkout")

# The back-office side: `OrdersFulfilmentService`.
fulfilment = orders.feature("Fulfilment")

# Not enough units. The payload says which product, and how many are left.
OutOfStock = orders.failure("OutOfStock", "OUT_OF_STOCK", payload=Shortage)

# An order line names a product that does not exist.
UnknownProduct = orders.failure("UnknownProduct", "UNKNOWN_PRODUCT")

# The same product was listed on two lines.
DuplicateLine = orders.failure("DuplicateLine", "DUPLICATE_LINE")

# No order has that id.
OrderNotFound = orders.failure("OrderNotFound", "ORDER_NOT_FOUND")

# The order has already been shipped.
AlreadyShipped = orders.failure("AlreadyShipped", "ALREADY_SHIPPED")

# --- The transaction (declaration only) --------------------------------------
# The statements below say *what must happen atomically*. No pack generates it:
# app/services/orders.py implements it by hand with one SQLite transaction.

# Step: take the requested units off the shelf. `PARTICIPANT` means it joins the
# caller's transaction instead of opening its own.
ReserveStock = orders.operation(
    "ReserveStock",
    Operation(input=NewOrder)
    .failures(OutOfStock, UnknownProduct, DuplicateLine)
    .effects(reads=True, writes=True, transaction=dryv.Participation.PARTICIPANT),
)

# Step: write the order and its lines.
RecordOrder = orders.operation(
    "RecordOrder",
    Operation(input=NewOrder, output=Receipt).effects(
        writes=True, transaction=dryv.Participation.PARTICIPANT
    ),
)


# The plan, written as a function over a symbolic transaction. It never runs; calling
# it records the steps.
def place_order(tx: Transaction[NewOrder]) -> Result[Receipt]:
    # First reserve the stock...
    tx.call("reserve", ReserveStock, tx.input)
    # ...then record the order...
    receipt = tx.call("record", RecordOrder, tx.input)
    # ...and return what was recorded.
    return result(Receipt, receipt)


# Name the plan. Serializable: two buyers cannot both take the last unit.
PlaceOrderPlan = orders.transaction(
    "PlaceOrderPlan",
    # The strongest isolation level.
    isolation=dryv.Isolation.SERIALIZABLE,
    # What goes in.
    input=NewOrder,
    # What comes out.
    output=Receipt,
    # The steps.
    steps=place_order,
)

# --- The operations people call ----------------------------------------------

# Place an order. Only a signed-in shopper may.
PlaceOrder = checkout.operation(
    "PlaceOrder",
    Operation(input=NewOrder, output=Receipt)
    # The Shopper policy is passed to the authorize hook.
    .requires(Shopper)
    # The three ways it can refuse.
    .failures(OutOfStock, UnknownProduct, DuplicateLine)
    # Shown in the generated code and API page.
    .description("Place an order, reserving stock for every line or for none"),
)

# Say that the operation is carried out by the plan above (declaration only).
PlaceOrder.query(PlaceOrderPlan)

# Say that it publishes OrderPlaced (declaration only).
PlaceOrder.emits(OrderPlaced)

# POST /shop/orders/checkout
PlaceOrder.facets(
    dryv.OperationFacets(
        http=Http.post("/checkout")
        # The order is the JSON body.
        .input(PlaceOrder.input, body())
        # 201 Created with the receipt.
        .output(PlaceOrder.output, respond(201))
        # Not enough stock is a conflict.
        .failure(OutOfStock, status=409)
        # An unknown product is "not found".
        .failure(UnknownProduct, status=404)
        # A repeated line also conflicts. (Not 422: that status already means "the
        # request does not match the schema".)
        .failure(DuplicateLine, status=409)
    )
)

# The caller's own orders, newest first. `array=True` returns a list.
ListMyOrders = checkout.operation(
    "ListMyOrders",
    Operation(output=Receipt, array=True)
    .requires(Shopper)
    # Shown in the generated code and API page.
    .description("The caller's own orders, newest first"),
)

# GET /shop/orders/mine
ListMyOrders.facets(
    dryv.OperationFacets(
        http=Http.get("/mine").output(ListMyOrders.output, respond(200))
    )
)

# Every order, for the warehouse. Staff only.
ListOrders = fulfilment.operation(
    "ListOrders",
    Operation(output=Receipt, array=True)
    .requires(Staff)
    # Shown in the generated code and API page.
    .description("Every order, newest first (staff only)"),
)

# GET /office/orders/queue
ListOrders.facets(
    dryv.OperationFacets(
        http=Http.get("/queue").output(ListOrders.output, respond(200))
    )
)


# Which order to ship.
class OrderKey(Input):
    # The order's id.
    id = Field(Id)


# Mark an order as shipped. Staff only.
ShipOrder = fulfilment.operation(
    "ShipOrder",
    Operation(input=OrderKey, output=Receipt)
    .requires(Staff)
    # It may not exist, or may already be gone.
    .failures(OrderNotFound, AlreadyShipped)
    # Shown in the generated code and API page.
    .description("Mark an order as shipped (staff only)"),
)

# Say that it publishes OrderShipped (declaration only).
ShipOrder.emits(OrderShipped)

# POST /office/orders/{id}/ship
ShipOrder.facets(
    dryv.OperationFacets(
        http=Http.post("/{id}/ship")
        # The id comes from the path: `{id}` in the address places the field `id`.
        # 200 with the updated order.
        .output(ShipOrder.output, respond(200))
        # Unknown order.
        .failure(OrderNotFound, status=404)
        # Shipping twice is a conflict.
        .failure(AlreadyShipped, status=409)
    )
)
