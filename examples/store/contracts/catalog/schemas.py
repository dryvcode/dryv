"""What the shop sells. These schemas become Pydantic models, Zod schemas and a table."""

# The authoring entry point.
from dryv.author import dryv

# `Field` declares one attribute of a schema; `Schema` is the base class of all of them.
from dryv.author.schema import Field, Schema

# `sh.Facets` attaches extra meaning to a schema, here how it is stored.
from dryv.author.schema import helpers as sh

# `Storage` says "this schema is a database table".
from dryv.author.storage import Storage

# The reusable values declared once for the whole shop.
from shared.values import (
    Category,
    Cents,
    Description,
    Flag,
    Id,
    Name,
    PageNumber,
    PageSize,
    SearchText,
    Sku,
    Stock,
)

# Everything about the catalogue is named "catalog.*", and its HTTP routes start with
# /catalog (the application adds its own prefix in front).
catalog = dryv.Group("catalog").facets(
    dryv.GroupFacets(http=dryv.HttpScope("/catalog"))
)


# An abstract base: it has no model of its own use and no table, but whatever inherits it
# gets its field and its storage rule.
@catalog.schema("Entity", abstract=True)
class Entity(Schema):
    # Every entity is identified by a UUID. `system()` marks it as assigned by the server.
    id = Field(Id).system()

    # Storage meaning inherited by every subclass.
    @classmethod
    def facets(cls) -> sh.Facets:
        # `id` is the primary key.
        return sh.Facets(storage=Storage().identity(cls.id))


# What an invariant is allowed to look at: two prices.
class Priced(dryv.Composite):
    # What the shop charges now.
    priceCents = Field(Cents)
    # The full price, shown crossed out when it is higher.
    listPriceCents = Field(Cents)


# Give the pair of prices a name so an expression can ask for it.
PricedValue = catalog.property("Priced", dryv.Property.composite(Priced))


# The input of the rule below.
class Priceable(dryv.Context):
    # Any schema that has both price fields fits this slot.
    value = dryv.slot(PricedValue)


# A rule written once: the selling price never exceeds the list price.
NotAboveList = catalog.expression(
    # The rule's name.
    "NotAboveList",
    # What it needs to be given.
    contexts=Priceable,
    # The rule itself: priceCents <= listPriceCents.
    build=lambda context: dryv.expression.less_than_or_equal(
        context.field(Priceable.value).field(Priced.priceCents),
        context.field(Priceable.value).field(Priced.listPriceCents),
    ),
)


# A product on sale. It inherits `id` and the primary key from Entity.
@catalog.schema("Product", role=dryv.SchemaRole.ENTITY)
class Product(Entity):
    # The human-friendly code; unique (see `facets`).
    sku = Field(Sku)
    # The product's title.
    name = Field(Name)
    # A sentence or two shown on the product card.
    description = Field(Description)
    # Which shelf it is on; the catalogue can be filtered by it.
    category = Field(Category)
    # The selling price in cents.
    priceCents = Field(Cents)
    # The undiscounted price in cents.
    listPriceCents = Field(Cents)
    # Units available; placing an order lowers it.
    stock = Field(Stock)

    # Rules over several fields at once.
    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        # Checked by the Pydantic model, the Zod schema and a SQL CHECK constraint.
        return (
            dryv.Invariant(
                "priceNotAboveList",
                NotAboveList,
                message="price is above the list price",
            ),
        )

    # How a product is stored.
    @classmethod
    def facets(cls) -> sh.Facets:
        # Table "products", with a unique SKU and an index to filter by category.
        return sh.Facets(
            storage=Storage("products").unique(cls.sku).index(cls.category)
        )


# The body staff send to add a product: everything except the server-assigned id.
@catalog.schema("NewProduct", role=dryv.SchemaRole.REQUEST)
class NewProduct(Schema):
    # Must not be in use already.
    sku = Field(Sku)
    # The product's title.
    name = Field(Name)
    # Shown on the product card.
    description = Field(Description)
    # Which shelf it goes on.
    category = Field(Category)
    # The selling price in cents.
    priceCents = Field(Cents)
    # The undiscounted price in cents.
    listPriceCents = Field(Cents)
    # Units delivered to the warehouse.
    stock = Field(Stock)

    # The same price rule as a stored product, so a bad request is refused with 422.
    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        # Reuses the expression rather than repeating it.
        return (
            dryv.Invariant(
                "priceNotAboveList",
                NotAboveList,
                message="price is above the list price",
            ),
        )


# The query string of the catalogue page. `default` and `optional` make parameters
# omittable, so GET /products with no parameters works.
@catalog.schema("CatalogQuery", role=dryv.SchemaRole.QUERY)
class CatalogQuery(Schema):
    # Only products whose name or description contains this text.
    search = Field(SearchText).optional()
    # Only this shelf.
    category = Field(Category).optional()
    # Only products with stock left.
    inStockOnly = Field(Flag).default(False)
    # Which page to return.
    page = Field(PageNumber).default(1)
    # How many products per page.
    pageSize = Field(PageSize).default(6)
