"""Orders and their lines: relations between tables and a composite primary key."""

# The authoring entry point.
from dryv.author import dryv

# `relation` links a field to a field of another schema.
from dryv.author.schema import Field, Relation, Schema, relation

# Extra meaning for a schema.
from dryv.author.schema import helpers as sh

# Marks a schema as a table.
from dryv.author.storage import Storage

# The product a line points at.
from catalog.schemas import Product

# The buyer an order points at.
from customers.schemas import Customer

# Shared values.
from shared.values import (
    Cents,
    Id,
    Instant,
    Name,
    OrderStatus,
    OrderTotal,
    Quantity,
    Stock,
)

# Names are "orders.*" and routes start with /orders.
orders = dryv.Group("orders").facets(dryv.GroupFacets(http=dryv.HttpScope("/orders")))


# One order.
@orders.schema("Order", role=dryv.SchemaRole.ENTITY)
class Order(Schema):
    # The primary key.
    id = Field(Id).system()
    # Who placed it.
    customerId = Field(Id)
    # Placed or shipped.
    status = Field(OrderStatus)
    # The sum of the lines at the time of ordering.
    totalCents = Field(OrderTotal)
    # When it was placed.
    placedAt = Field(Instant)

    # Links to other tables.
    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        # A foreign key to customers; a customer with orders cannot be deleted.
        return (relation(cls.customerId, Customer.id, on_delete="restrict"),)

    # How an order is stored.
    @classmethod
    def facets(cls) -> sh.Facets:
        # Table "orders", keyed by id, indexed to list one customer's orders quickly.
        return sh.Facets(
            storage=Storage("orders").identity(cls.id).index(cls.customerId)
        )


# One product on one order.
@orders.schema("OrderLine", role=dryv.SchemaRole.ENTITY)
class OrderLine(Schema):
    # The order this line belongs to.
    orderId = Field(Id)
    # What was bought.
    productId = Field(Id)
    # The product's name when it was bought, so later renames do not rewrite history.
    productName = Field(Name)
    # How many.
    quantity = Field(Quantity)
    # The price of one unit when it was bought.
    unitPriceCents = Field(Cents)

    # Links to other tables.
    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        # Deleting an order deletes its lines; a product that was sold cannot be deleted.
        return (
            relation(cls.orderId, Order.id, on_delete="cascade"),
            relation(cls.productId, Product.id, on_delete="restrict"),
        )

    # How a line is stored.
    @classmethod
    def facets(cls) -> sh.Facets:
        # A composite primary key: a product appears at most once per order.
        return sh.Facets(
            storage=Storage("order_lines").identity(cls.orderId, cls.productId)
        )


# One line of a new order as the customer sends it. No price: the server decides prices.
@orders.schema("RequestedLine", role=dryv.SchemaRole.REQUEST)
class RequestedLine(Schema):
    # Which product.
    productId = Field(Id)
    # How many.
    quantity = Field(Quantity)


# The body of "place an order".
@orders.schema("NewOrder", role=dryv.SchemaRole.REQUEST)
class NewOrder(Schema):
    # Between 1 and 20 lines; the generated models reject an empty order.
    lines = Field(RequestedLine).array(min=1, max=20)


# An order as it is returned: the stored order with its lines and the buyer's name.
@orders.schema("Receipt", role=dryv.SchemaRole.RESPONSE)
class Receipt(Schema):
    # The order's id.
    id = Field(Id)
    # Who placed it.
    customerName = Field(Name)
    # Placed or shipped.
    status = Field(OrderStatus)
    # What was paid.
    totalCents = Field(OrderTotal)
    # When it was placed.
    placedAt = Field(Instant)
    # The lines, as a nested list.
    lines = Field(OrderLine).array()


# Which product was short, sent back with the OutOfStock failure.
@orders.schema("Shortage", role=dryv.SchemaRole.VALUE)
class Shortage(Schema):
    # The product that ran short.
    productId = Field(Id)
    # Its name, for the error message.
    productName = Field(Name)
    # How many units are actually left.
    available = Field(Stock)
