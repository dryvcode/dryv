"""The catalogue queries. The routes, models and validation around them are generated."""

import sqlite3
import uuid

# Each application has its own generated package, with only its own services.
from _generated.office.api.failures import DuplicateSku
from _generated.office.api.models import NewProduct
from _generated.office.api.models import Product as OfficeProduct
from _generated.office.api.routers import CatalogInventoryService
from _generated.shop.api.failures import ProductNotFound
from _generated.shop.api.models import CatalogQuery, Product, ProductPage
from _generated.shop.api.routers import CatalogBrowseService
from app.database import Database

COLUMNS = "id, sku, name, description, category, price_cents, list_price_cents, stock"

# One fixed statement: an absent filter is bound as NULL and switches its test off.
MATCHING = """
    FROM products
    WHERE (:category IS NULL OR category = :category)
      AND (:pattern IS NULL
           OR name LIKE :pattern ESCAPE '\\' OR description LIKE :pattern ESCAPE '\\')
      AND (:in_stock_only = 0 OR stock > 0)
"""


def contains(text: str) -> str:
    """A LIKE pattern matching the text literally, so `%` is not a wildcard."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class Browse(CatalogBrowseService):
    def __init__(self, database: Database) -> None:
        self.database = database

    async def list_products(self, *, input: CatalogQuery) -> ProductPage:
        values: dict[str, str | int | None] = {
            "category": input.category,
            "pattern": contains(input.search) if input.search else None,
            "in_stock_only": int(input.in_stock_only),
            "limit": input.page_size,
            "offset": (input.page - 1) * input.page_size,
        }
        with self.database.connect() as connection:
            total = connection.execute(
                f"SELECT COUNT(*) {MATCHING}", values
            ).fetchone()[0]
            rows = connection.execute(
                f"SELECT {COLUMNS} {MATCHING} ORDER BY name, id LIMIT :limit OFFSET :offset",
                values,
            ).fetchall()
        return ProductPage(
            items=[Product.model_validate(dict(row)) for row in rows], total=total
        )

    async def get_product(self, *, id: str) -> Product:
        with self.database.connect() as connection:
            row = connection.execute(
                f"SELECT {COLUMNS} FROM products WHERE id = ?", (id,)
            ).fetchone()
        if row is None:
            raise ProductNotFound("no product has that id")
        return Product.model_validate(dict(row))


class Inventory(CatalogInventoryService):
    def __init__(self, database: Database) -> None:
        self.database = database

    async def add_product(self, *, input: NewProduct) -> OfficeProduct:
        product = OfficeProduct.model_validate(
            {"id": str(uuid.uuid4()), **input.model_dump(by_alias=True)}
        )
        try:
            with self.database.transaction() as connection:
                connection.execute(
                    f"INSERT INTO products ({COLUMNS}) VALUES"
                    " (:id, :sku, :name, :description, :category,"
                    " :price_cents, :list_price_cents, :stock)",
                    product.model_dump(by_alias=False),
                )
        except sqlite3.IntegrityError as error:
            # The unique index on `sku` is generated from the contract.
            if "products.sku" not in str(error):
                raise
            raise DuplicateSku(f"the SKU {input.sku} is already in use") from error
        return product
