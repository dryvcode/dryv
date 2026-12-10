"""Values shared by every part of the shop: identifiers, text, money, enums and a page.

A "property" is a named, reusable type with its rules. Each one becomes a Python alias in
`_generated/<app>/api/models` and a Zod schema in `_generated/web/<app>/schemas`.
"""

# Python's standard Enum is how a closed set of values is written.
from enum import Enum

# `dryv` is the authoring entry point: everything below is a method or class on it.
from dryv.author import dryv

# `Parameter` is a type placeholder and `Type` builds type expressions; both make generics.
from dryv.author.type import Parameter, Type

# A group is a namespace. Qualified names such as "shared.Id" come from it.
shared = dryv.Group("shared")

# Text that must be a UUID. Both the API and the browser reject anything else.
Id = shared.property("Id", dryv.Property.string.uuid())

# A short human name, 1 to 80 characters. Used for products and people.
Name = shared.property("Name", dryv.Property.string().length(min=1, max=80))

# Longer free text, at most 400 characters.
Description = shared.property(
    "Description", dryv.Property.string().length(min=1, max=400)
)

# An e-mail address; the format is validated by the generated models.
Email = shared.property("Email", dryv.Property.string.email())

# A stock keeping unit such as "mug-blue": a lower-case slug of 3 to 32 characters.
Sku = shared.property("Sku", dryv.Property.string.slug().length(min=3, max=32))

# Money is whole cents, so no rounding errors. Never negative.
Cents = shared.property("Cents", dryv.Property.integer().range(min=0, max=100_000_000))

# What a whole order costs. No upper limit: many lines of many units add up.
OrderTotal = shared.property("OrderTotal", dryv.Property.integer().range(min=0))

# How many units are on the shelf. Zero means sold out.
Stock = shared.property("Stock", dryv.Property.integer().range(min=0, max=1_000_000))

# How many units one order line asks for: at least one, at most 100.
Quantity = shared.property("Quantity", dryv.Property.integer().range(min=1, max=100))

# A page number, starting at 1.
PageNumber = shared.property(
    "PageNumber", dryv.Property.integer().range(min=1, max=10_000)
)

# How many items one page holds. The upper bound stops a caller asking for everything.
PageSize = shared.property("PageSize", dryv.Property.integer().range(min=1, max=48))

# A count of matching rows, used to work out how many pages there are.
Total = shared.property("Total", dryv.Property.integer().range(min=0))

# What a customer typed into the search box.
SearchText = shared.property("SearchText", dryv.Property.string().length(min=1, max=60))

# A yes/no value.
Flag = shared.property("Flag", dryv.Property.boolean())

# A moment in time, written as ISO 8601 text.
Instant = shared.property("Instant", dryv.Property.temporal.datetime())


# The shelves of the shop.
class Categories(Enum):
    # Mugs, plates and the like.
    kitchen = "kitchen"
    # Notebooks and pens.
    stationery = "stationery"
    # Shirts and bags.
    apparel = "apparel"


# Becomes a Python StrEnum, a Zod enum and a SQL CHECK constraint.
Category = shared.property("Category", dryv.Property.enum(Categories))


# Where an order is in its life.
class OrderStatuses(Enum):
    # Paid for and waiting to be packed.
    placed = "placed"
    # Left the warehouse.
    shipped = "shipped"


# The same three outputs as Category: StrEnum, Zod enum, SQL CHECK.
OrderStatus = shared.property("OrderStatus", dryv.Property.enum(OrderStatuses))


# Who a signed-in person is.
class Roles(Enum):
    # Buys things.
    customer = "customer"
    # Works in the back office.
    staff = "staff"


# Stored with each customer; the hand-written authorization hook reads it.
Role = shared.property("Role", dryv.Property.enum(Roles))

# A placeholder for "whatever is being listed".
Item = Parameter("Item")

# A generic page: one definition, usable for any item type. Each use (see `ProductPage`
# in catalog/operations.py) generates a concrete, fully typed class and Zod schema.
Page = shared.generic(
    # The name of the generic.
    "Page",
    # The types a user of it has to supply.
    parameters=(Item,),
    # The shape: the items of this page, and how many items match in total.
    body=Type.object({"items": Type.parameter(Item).array(), "total": Type.ref(Total)}),
)
