"""Orders.

The contract declares that placing an order is one serializable transaction
(`PlaceOrderPlan` in contracts/orders/operations.py). No pack generates that, so
`place_order` below is where it is honoured, by hand.
"""

import sqlite3
import uuid
from datetime import UTC, datetime

from _generated.office.api.failures import AlreadyShipped, OrderNotFound
from _generated.office.api.models import Receipt as OfficeReceipt
from _generated.office.api.routers import OrdersFulfilmentService
from _generated.shop.api.failures import DuplicateLine, OutOfStock, UnknownProduct
from _generated.shop.api.models import NewOrder, Receipt, Shortage
from _generated.shop.api.routers import OrdersCheckoutService
from app.auth import current_user
from app.database import Database

RECEIPTS = """
    SELECT orders.id, customers.name AS customer_name, orders.status,
           orders.total_cents, orders.placed_at
    FROM orders JOIN customers ON customers.id = orders.customer_id
    WHERE (:order_id IS NULL OR orders.id = :order_id)
      AND (:customer_id IS NULL OR orders.customer_id = :customer_id)
    ORDER BY orders.placed_at DESC, orders.id
"""


def receipts(
    connection: sqlite3.Connection,
    *,
    order_id: str | None = None,
    customer_id: str | None = None,
) -> list[dict[str, object]]:
    """Orders with their lines, as data either application's `Receipt` accepts."""
    found: list[dict[str, object]] = []
    filters = {"order_id": order_id, "customer_id": customer_id}
    for order in connection.execute(RECEIPTS, filters).fetchall():
        lines = connection.execute(
            "SELECT order_id, product_id, product_name, quantity, unit_price_cents"
            " FROM order_lines WHERE order_id = ? ORDER BY product_name",
            (order["id"],),
        ).fetchall()
        found.append({**dict(order), "lines": [dict(line) for line in lines]})
    return found


class Checkout(OrdersCheckoutService):
    def __init__(self, database: Database) -> None:
        self.database = database

    async def place_order(self, *, input: NewOrder) -> Receipt:
        if len({line.product_id for line in input.lines}) != len(input.lines):
            raise DuplicateLine("list each product once")
        order_id = str(uuid.uuid4())
        # Any exception inside this block undoes every stock change made in it.
        with self.database.transaction() as connection:
            lines: list[tuple[str, str, str, int, int]] = []
            for line in input.lines:
                product = connection.execute(
                    "SELECT name, price_cents, stock FROM products WHERE id = ?",
                    (line.product_id,),
                ).fetchone()
                if product is None:
                    raise UnknownProduct("a product in your order no longer exists")
                if product["stock"] < line.quantity:
                    raise OutOfStock(
                        Shortage.model_validate(
                            {
                                "product_id": line.product_id,
                                "product_name": product["name"],
                                "available": product["stock"],
                            }
                        ),
                        f"only {product['stock']} of {product['name']} left",
                    )
                connection.execute(
                    "UPDATE products SET stock = stock - ? WHERE id = ?",
                    (line.quantity, line.product_id),
                )
                lines.append(
                    (
                        order_id,
                        line.product_id,
                        product["name"],
                        line.quantity,
                        product["price_cents"],
                    )
                )
            connection.execute(
                "INSERT INTO orders (id, customer_id, status, total_cents, placed_at)"
                " VALUES (?, ?, 'placed', ?, ?)",
                (
                    order_id,
                    current_user().id,
                    sum(quantity * price for *_, quantity, price in lines),
                    datetime.now(UTC).isoformat(),
                ),
            )
            connection.executemany(
                "INSERT INTO order_lines"
                " (order_id, product_id, product_name, quantity, unit_price_cents)"
                " VALUES (?, ?, ?, ?, ?)",
                lines,
            )
            return Receipt.model_validate(receipts(connection, order_id=order_id)[0])

    async def list_my_orders(self) -> list[Receipt]:
        with self.database.connect() as connection:
            rows = receipts(connection, customer_id=current_user().id)
        return [Receipt.model_validate(row) for row in rows]


class Fulfilment(OrdersFulfilmentService):
    def __init__(self, database: Database) -> None:
        self.database = database

    async def list_orders(self) -> list[OfficeReceipt]:
        with self.database.connect() as connection:
            rows = receipts(connection)
        return [OfficeReceipt.model_validate(row) for row in rows]

    async def ship_order(self, *, id: str) -> OfficeReceipt:
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT status FROM orders WHERE id = ?", (id,)
            ).fetchone()
            if row is None:
                raise OrderNotFound("no order has that id")
            if row["status"] == "shipped":
                raise AlreadyShipped("that order has already been shipped")
            connection.execute(
                "UPDATE orders SET status = 'shipped' WHERE id = ?", (id,)
            )
            return OfficeReceipt.model_validate(receipts(connection, order_id=id)[0])
