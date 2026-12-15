"""Frozen pre-rewrite catalog declarations for independent verification.

This reference intentionally uses internal builders and is not a maintained public consumer.
The maintained public consumer is catalog_app.py.

Catalog and ordering example application used by the compiler tests.

A mid-sized multi-group application that exercises features, applications and surfaces.
"""

from __future__ import annotations

from dryv.author.modules.behavior.behavior import body as body
from dryv.author.modules.behavior.behavior import event as event
from dryv.author.modules.behavior.behavior import failure as failure
from dryv.author.modules.behavior.behavior import http as http
from dryv.author.modules.behavior.behavior import operation as operation
from dryv.author.modules.behavior.behavior import path as path
from dryv.author.modules.behavior.behavior import policy as policy
from dryv.author.modules.behavior.behavior import port as port
from dryv.author.modules.behavior.behavior import query_object as query_object
from dryv.author.modules.behavior.behavior import respond as respond
from dryv.author.modules.behavior.expressions import expression as expression
from dryv.author.modules.behavior.orchestration import operation_step as operation_step
from dryv.author.modules.behavior.orchestration import workflow as workflow
from dryv.author.modules.composition.composition import application as application
from dryv.author.modules.composition.composition import dryv as dryv
from dryv.author.modules.foundation.properties import prop as prop
from dryv.author.modules.interaction.interaction import output_from as output_from
from dryv.author.modules.interaction.interaction import part as part
from dryv.author.modules.interaction.interaction import surface as surface
from dryv.author.modules.interaction.interaction import view as view
from dryv.author.modules.schema.schemas import field as field
from dryv.author.modules.schema.schemas import schema as schema
from dryv.author.modules.schema.schemas import storage as storage

# -- shared ---------------------------------------------------------------------------
shared = dryv.group("shared")
shared_properties = shared.properties(
    {
        "Id": prop.string.uuid(),
        "Text": prop.string(),
        "Count": prop.number.integer(range={"min": 0}),
        "Money": prop.number.money(minor_units=True, currency="KES", range={"min": 0}),
        "Coordinate": prop.number(),
        "Timestamp": prop.string(),
        "Flag": prop.boolean(),
    }
)
shared_failures = shared.failures(
    {
        "NotFound": failure("not_found").description(
            "The requested Catalog resource does not exist."
        ),
        "BusinessUnavailable": failure("business_unavailable").description(
            "The business cannot currently serve the requested action."
        ),
    }
)
Id = shared_properties.Id
Text = shared_properties.Text
Count = shared_properties.Count
Money = shared_properties.Money
Timestamp = shared_properties.Timestamp
NotFound = shared_failures.NotFound
Unavailable = shared_failures.BusinessUnavailable

# -- business -------------------------------------------------------------------------
business = dryv.group("BusinessDomain").description(
    "Businesses, their identity, location, ownership and live operating state."
)
business_discovery = business.feature("Discovery")
business_merchant = business.feature("Merchant")
business_properties = business.properties(
    {
        "BusinessKind": prop.enum(
            {
                "mamaMboga": "mama-mboga",
                "kinyozi": "kinyozi",
                "mamaFua": "mama-fua",
                "shop": "shop",
                "restaurant": "restaurant",
                "other": "other",
            }
        ),
        "BusinessStatus": prop.enum(["offline", "open", "busy"]),
    }
)
business_policies = business.policies(
    {
        "ManageBusiness": policy()
        .role("authorization")
        .description("The caller may manage the referenced business.")
    }
)
business_schemas = business_discovery.schemas(
    {
        "Business": schema(
            {
                "id": field(Id).system(),
                "name": field(Text),
                "kind": field(business_properties.BusinessKind),
                "description": field(Text).optional(),
                "phone": field(Text).optional(),
                "whatsapp": field(Text).optional(),
                "latitude": field(shared_properties.Coordinate),
                "longitude": field(shared_properties.Coordinate),
                "status": field(business_properties.BusinessStatus).query(filter="*"),
                "updatedAt": field(Timestamp).system(),
            }
        )
        .role("entity")
        .facets(
            storage=storage("BusinessStore").indexes(
                {"fields": ["kind"], "name": "by-kind"},
                {"fields": ["status"], "name": "by-status"},
            )
        ),
        "BusinessHours": schema(
            {
                "id": field(Id).system(),
                "businessId": field(Id).create_only().query(filter="*"),
                "day": field(Text),
                "opensAt": field(Text),
                "closesAt": field(Text),
            }
        ).role("value"),
    }
) | business_merchant.schemas(
    {
        "BusinessStatusUpdate": schema({"status": field(business_properties.BusinessStatus)}).role(
            "command"
        )
    }
)
business_events = business.events(
    {
        "BusinessStatusChanged": event()
        .role("domain")
        .payload(business_schemas.Business)
        .delivery("at-least-once")
    }
)
update_business_status = (
    operation()
    .role("update")
    .tags("merchant")
    .inputs(port("businessId", Id), port("update", business_schemas.BusinessStatusUpdate))
    .outputs(port("business", business_schemas.Business))
    .failures(NotFound)
    .emits(business_events.BusinessStatusChanged)
    .authenticated()
    .requires(business_policies.ManageBusiness)
)
update_business_status.facets(
    http=http("PATCH", "/businesses/{businessId}/status")
    .input(update_business_status.input(0), path("businessId"))
    .input(update_business_status.input(1), body())
    .output(update_business_status.output(0), respond(200))
    .failure(NotFound, 404)
)
business_merchant.operations({"UpdateBusinessStatus": update_business_status})

# -- catalog --------------------------------------------------------------------------
catalog = dryv.group("CatalogDomain").description(
    "Products, services, pricing and live item availability."
)
catalog_discovery = catalog.feature("Discovery")
catalog_merchant = catalog.feature("Merchant")
catalog_properties = catalog.properties(
    {
        "CatalogKind": prop.enum({"product": "product", "service": "service"}),
        "AvailabilityStatus": prop.enum(["available", "low-stock", "unavailable"]),
    }
)
catalog_schemas = catalog_discovery.schemas(
    {
        "CatalogItem": schema(
            {
                "id": field(Id).system(),
                "businessId": field(Id).create_only().query(filter="*"),
                "kind": field(catalog_properties.CatalogKind).query(filter="*"),
                "name": field(Text),
                "description": field(Text).optional(),
                "price": field(Money),
                "currency": field(Text),
                "discountAmount": field(Money).optional(),
                "active": field(shared_properties.Flag).query(filter="*"),
            }
        )
        .role("entity")
        .facets(
            storage=storage("CatalogStore").indexes(
                {"fields": ["businessId", "kind"], "name": "by-business-kind"}
            )
        ),
    }
) | catalog_merchant.schemas(
    {
        "ItemAvailability": schema(
            {
                "id": field(Id).system(),
                "itemId": field(Id).create_only().query(filter="*"),
                "status": field(catalog_properties.AvailabilityStatus).query(filter="*"),
                "quantity": field(Count).optional(),
                "updatedAt": field(Timestamp).system(),
            }
        ).role("value"),
        "AvailabilityUpdate": schema(
            {
                "status": field(catalog_properties.AvailabilityStatus),
                "quantity": field(Count).optional(),
            }
        ).role("command"),
    }
)
catalog_results = catalog_discovery.schemas(
    {"CatalogList": schema({"items": field(catalog_schemas.CatalogItem).array()}).role("response")}
)
catalog_events = catalog.events(
    {
        "AvailabilityChanged": event()
        .role("domain")
        .payload(catalog_schemas.ItemAvailability)
        .delivery("at-least-once")
    }
)
list_catalog = (
    operation()
    .role("list")
    .tags("public")
    .inputs(port("businessId", Id))
    .outputs(port("catalog", catalog_results.CatalogList))
)
list_catalog.facets(
    http=http("GET", "/businesses/{businessId}/catalog")
    .input(list_catalog.input(0), path("businessId"))
    .output(list_catalog.output(0), respond(200))
)
update_availability = (
    operation()
    .role("update")
    .tags("merchant")
    .inputs(port("itemId", Id), port("update", catalog_schemas.AvailabilityUpdate))
    .outputs(port("availability", catalog_schemas.ItemAvailability))
    .failures(NotFound)
    .emits(catalog_events.AvailabilityChanged)
    .authenticated()
    .requires(business_policies.ManageBusiness)
)
update_availability.facets(
    http=http("PATCH", "/catalog/{itemId}/availability")
    .input(update_availability.input(0), path("itemId"))
    .input(update_availability.input(1), body())
)
catalog_operations = catalog_discovery.operations(
    {"ListCatalog": list_catalog}
) | catalog_merchant.operations({"UpdateAvailability": update_availability})

# -- queue ----------------------------------------------------------------------------
queue = dryv.group("QueueDomain").description(
    "Business queues and customer positions for service businesses."
)
queue_discovery = queue.feature("Discovery")
queue_merchant = queue.feature("Merchant")
queue_properties = queue.properties(
    {
        "QueueStatus": prop.enum(
            {
                "waiting": "waiting",
                "serving": "serving",
                "completed": "completed",
                "cancelled": "cancelled",
            }
        )
    }
)
queue_schemas = queue_discovery.schemas(
    {
        "QueueEntry": schema(
            {
                "id": field(Id).system(),
                "businessId": field(Id).create_only().query(filter="*"),
                "customerLabel": field(Text),
                "position": field(Count).system(),
                "status": field(queue_properties.QueueStatus).query(filter="*"),
                "joinedAt": field(Timestamp).system(),
            }
        )
        .role("entity")
        .facets(
            storage=storage("QueueStore").indexes(
                {"fields": ["businessId", "status"], "name": "active-queue"}
            )
        ),
        "JoinQueueRequest": schema({"customerLabel": field(Text)}).role("request"),
    }
)
queue_results = queue_merchant.schemas(
    {
        "AdvanceQueueResult": schema({"entry": field(queue_schemas.QueueEntry).optional()}).role(
            "response"
        )
    }
)
queue_events = queue.events(
    {
        "QueueChanged": event()
        .role("domain")
        .payload(queue_schemas.QueueEntry)
        .delivery("at-least-once")
    }
)
join_queue = (
    operation()
    .role("create")
    .tags("public")
    .inputs(port("businessId", Id), port("request", queue_schemas.JoinQueueRequest))
    .outputs(port("entry", queue_schemas.QueueEntry))
    .failures(NotFound, Unavailable)
    .emits(queue_events.QueueChanged)
)
join_queue.facets(
    http=http("POST", "/businesses/{businessId}/queue")
    .input(join_queue.input(0), path("businessId"))
    .input(join_queue.input(1), body())
    .output(join_queue.output(0), respond(201))
)
advance_queue = (
    operation()
    .role("action")
    .tags("merchant")
    .inputs(port("businessId", Id))
    .outputs(port("result", queue_results.AdvanceQueueResult))
    .failures(NotFound)
    .emits(queue_events.QueueChanged)
    .authenticated()
    .requires(business_policies.ManageBusiness)
)
advance_queue.facets(
    http=http("POST", "/businesses/{businessId}/queue/advance").input(
        advance_queue.input(0), path("businessId")
    )
)
queue_operations = queue_discovery.operations(
    {"JoinQueue": join_queue}
) | queue_merchant.operations({"AdvanceQueue": advance_queue})

# -- commerce -------------------------------------------------------------------------
commerce = (
    dryv.group("CommerceDomain")
    .description("Carts and customer purchase flow.")
    .facets(storage_namespace="commerce")
)
commerce_cart = commerce.feature("Commerce")
commerce_properties = commerce.properties(
    {
        "CartStatus": prop.enum(
            {"active": "active", "submitted": "submitted", "cancelled": "cancelled"}
        )
    }
)
commerce_rules = commerce.expressions(
    {
        "QuantityPositive": expression.greater_than(
            expression.context("value", "quantity"), expression.value(0)
        )
    }
)
commerce_schemas = commerce_cart.schemas(
    {
        "Cart": schema(
            {
                "id": field(Id).system(),
                "businessId": field(Id).create_only(),
                "status": field(commerce_properties.CartStatus).query(filter=["equal", "in"]),
                "totalAmount": field(Money).system(),
                "createdAt": field(Timestamp).system(),
            }
        )
        .role("entity")
        .facets(storage=storage("CartStore")),
        "CartItem": schema(
            {
                "id": field(Id).system(),
                "cartId": field(Id).create_only().query(filter=["contains"]),
                "itemId": field(Id).create_only(),
                "quantity": field(Count),
                "unitPrice": field(Money).system(),
            }
        )
        .role("entity")
        .invariant(
            "quantityPositive",
            commerce_rules.QuantityPositive,
            message="Quantity must be at least 1",
        )
        .facets(
            storage=storage("CartItemStore").indexes({"fields": ["cartId"], "name": "by-cart"})
        ),
        "AddCartItemRequest": schema({"itemId": field(Id), "quantity": field(Count)})
        .role("request")
        .invariant(
            "quantityPositive",
            commerce_rules.QuantityPositive,
            message="Quantity must be at least 1",
        ),
    }
)
commerce_events = commerce.events(
    {
        "CartSubmitted": event()
        .role("domain")
        .payload(commerce_schemas.Cart)
        .delivery("at-least-once")
    }
)
add_cart_item = (
    operation()
    .role("action")
    .tags("public")
    .inputs(port("cartId", Id), port("request", commerce_schemas.AddCartItemRequest))
    .outputs(port("cart", commerce_schemas.Cart))
    .failures(NotFound, Unavailable)
)
add_cart_item.facets(
    http=http("POST", "/carts/{cartId}/items")
    .input(add_cart_item.input(0), path("cartId"))
    .input(add_cart_item.input(1), body())
    .output(add_cart_item.output(0), respond(200))
)
checkout_cart = (
    operation()
    .role("action")
    .tags("public")
    .inputs(port("cartId", Id))
    .outputs(port("cart", commerce_schemas.Cart))
    .failures(NotFound, Unavailable)
    .emits(commerce_events.CartSubmitted)
)
checkout_cart.facets(
    http=http("POST", "/carts/{cartId}/checkout")
    .input(checkout_cart.input(0), path("cartId"))
    .output(checkout_cart.output(0), respond(200))
)
commerce_operations = commerce_cart.operations(
    {"AddCartItem": add_cart_item, "CheckoutCart": checkout_cart}
)
checkout_flow = (
    workflow()
    .role("process")
    .inputs(port("cartId", Id), port("request", commerce_schemas.AddCartItemRequest))
)
add_item_step = (
    operation_step(commerce_operations.AddCartItem)
    .input(0, checkout_flow.input(0))
    .input(1, checkout_flow.input(1))
)
checkout_step = operation_step(commerce_operations.CheckoutCart).input(0, checkout_flow.input(0))
checkout_flow.steps({"addItem": add_item_step, "checkout": checkout_step}).start(
    "addItem"
).transition("addItem", "checkout")
commerce_cart.workflows({"CheckoutWorkflow": checkout_flow})

# -- discovery ------------------------------------------------------------------------
discovery = dryv.group("DiscoveryDomain").description(
    "Anonymous customer discovery and public business presentation."
)
discovery_feature = discovery.feature("Discovery")
discovery_schemas = discovery_feature.schemas(
    {
        "DiscoverBusinessesRequest": schema({"query": field(Text).optional()}).role("query"),
        "DiscoverBusinessesResult": schema(
            {"businesses": field(business_schemas.Business).array()}
        ).role("response"),
    }
)
discover_businesses = (
    operation()
    .role("search")
    .tags("public")
    .inputs(port("query", discovery_schemas.DiscoverBusinessesRequest))
    .outputs(port("result", discovery_schemas.DiscoverBusinessesResult))
)
discover_businesses.facets(
    http=http("GET", "/businesses")
    .input(discover_businesses.input(0), query_object())
    .output(discover_businesses.output(0), respond(200))
)
get_business = (
    operation()
    .role("detail")
    .tags("public")
    .inputs(port("businessId", Id))
    .outputs(port("business", business_schemas.Business))
    .failures(NotFound)
)
get_business.facets(
    http=http("GET", "/businesses/{businessId}")
    .input(get_business.input(0), path("businessId"))
    .output(get_business.output(0), respond(200))
    .failure(NotFound, 404)
)
discovery_operations = discovery_feature.operations(
    {"DiscoverBusinesses": discover_businesses, "GetBusiness": get_business}
)
discovery_view = (
    view()
    .role("search")
    .parts(
        {
            "results": part.present(
                output_from(discovery_operations.DiscoverBusinesses.output(0), ["businesses"])
            ),
            "catalog": part.present(
                output_from(catalog_operations.ListCatalog.output(0), ["items"])
            ),
            "queue": part.present(output_from(queue_operations.JoinQueue.output(0))),
        }
    )
)
discovery_feature.views({"DiscoveryView": discovery_view})

# -- experience -----------------------------------------------------------------------
experience = dryv.group("experience").description(
    "Catalog application composition. Features live in their domain groups."
)
experience_surfaces = experience.surfaces({"Web": surface.web()})
discovery_view.presentation("web", experience_surfaces.Web)
experience.applications({"CatalogApplication": application().surfaces(experience_surfaces.Web)})

app = dryv.app("catalog").groups(shared, business, catalog, queue, commerce, discovery, experience)
