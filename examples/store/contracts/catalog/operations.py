"""What can be done with the catalogue.

An operation is a contract: input, output, failures and access rules. The backend pack
generates its route and an abstract service method; the web pack generates a client
function. The body of the method (the SQL) is written by hand in app/services/catalog.py.
"""

# The authoring entry point.
from dryv.author import dryv

# HTTP binding helpers: where each input comes from and what status is returned.
from dryv.author.http import Http, body, query_object, respond

# `Input` groups loose operation parameters; `Operation` declares one operation.
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation

# `Field` declares an attribute of an Input.
from dryv.author.schema import Field

# `Type.ref` names the type that fills a generic's placeholder.
from dryv.author.type import Type

# The schemas these operations take and return.
from catalog.schemas import CatalogQuery, NewProduct, Product, catalog

# `Staff` is the policy that guards back-office operations.
from customers.policies import Staff

# The identifier type and the generic page.
from shared.values import Id, Page

# A concrete page of products. Becomes the class `ProductPage` with `items: list[Product]`.
ProductPage = catalog.property("ProductPage", Page.apply(Type.ref(Product)))

# A feature becomes one service class and one router: `CatalogBrowseService`.
browse = catalog.feature("Browse")

# The back-office half of the catalogue: `CatalogInventoryService`.
inventory = catalog.feature("Inventory")

# A declared failure becomes an exception class, `ProductNotFound`.
ProductNotFound = catalog.failure("ProductNotFound", "PRODUCT_NOT_FOUND")

# Raised when staff reuse a SKU.
DuplicateSku = catalog.failure("DuplicateSku", "DUPLICATE_SKU")

# List the catalogue: query in, one page of products out. Anyone may call it.
ListProducts = browse.operation(
    "ListProducts",
    Operation(input=CatalogQuery, output=ProductPage)
    # The text appears in the generated docstrings and on the /docs page.
    .description("Browse the catalogue, filtered and one page at a time"),
)

# How ListProducts looks over HTTP: GET /shop/catalog/products?category=...&page=2
ListProducts.facets(
    dryv.OperationFacets(
        http=Http.get("/products")
        # The whole input schema is read from the query string.
        .input(ListProducts.input, query_object())
        # Success is 200 with the page as JSON.
        .output(ListProducts.output, respond(200))
    )
)


# The input of operations that name one product.
class ProductKey(Input):
    # Which product.
    id = Field(Id)


# Read one product.
GetProduct = browse.operation(
    "GetProduct",
    # It can fail with ProductNotFound.
    Operation(input=ProductKey, output=Product)
    .failures(ProductNotFound)
    # Shown in the generated code and API page.
    .description("Read one product"),
)

# GET /shop/catalog/products/{id}
GetProduct.facets(
    dryv.OperationFacets(
        http=Http.get("/products/{id}")
        # `id` comes from the URL path: `{id}` in the address places the field `id`.
        # Success is 200.
        .output(GetProduct.output, respond(200))
        # The failure is answered with 404.
        .failure(ProductNotFound, status=404)
    )
)

# Add a product to the catalogue.
AddProduct = inventory.operation(
    "AddProduct",
    # `requires` makes the generated router ask the authorize hook for the Staff policy.
    Operation(input=NewProduct, output=Product)
    .requires(Staff)
    .failures(DuplicateSku)
    # Shown in the generated code and API page.
    .description("Add a product to the catalogue (staff only)"),
)

# POST /office/catalog/products
AddProduct.facets(
    dryv.OperationFacets(
        http=Http.post("/products")
        # The new product is the JSON request body.
        .input(AddProduct.input, body())
        # 201 Created.
        .output(AddProduct.output, respond(201))
        # A taken SKU is a conflict.
        .failure(DuplicateSku, status=409)
    )
)
