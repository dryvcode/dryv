"""Public typed catalog consumer; catalog_reference.py preserves pre-rewrite declarations.

Schemas describe meaning, facets describe storage/transport, and the declarations below do
not implement operations, deliver events or execute a user interface.
"""

from __future__ import annotations

from enum import Enum

from dryv.author import dryv
from dryv.author.schema import Field, Invariant, Schema
from dryv.author.schema.role import COMMAND, ENTITY, QUERY, REQUEST, RESPONSE, VALUE

shared = dryv.Group("shared")
Id = shared.property("Id", dryv.Property.string.uuid())
Text = shared.property("Text", dryv.Property.string())
Count = shared.property("Count", dryv.Property.integer().range(min=0))
Money = shared.property(
    "Money", dryv.Property.number.money(currency="KES", minor_units=True).range(min=0)
)
Coordinate = shared.property("Coordinate", dryv.Property.number())
Timestamp = shared.property("Timestamp", dryv.Property.string())
Flag = shared.property("Flag", dryv.Property.boolean())
NotFound = shared.failure(
    "NotFound", "not_found", description="The requested Catalog resource does not exist."
)
Unavailable = shared.failure(
    "BusinessUnavailable",
    "business_unavailable",
    description="The business cannot currently serve the requested action.",
)

business = dryv.Group("BusinessDomain").description(
    "Businesses, their identity, location, ownership and live operating state."
)
business_discovery = business.feature("Discovery")
business_merchant = business.feature("Merchant")


class BusinessKindValues(Enum):
    mamaMboga = "mama-mboga"
    kinyozi = "kinyozi"
    mamaFua = "mama-fua"
    shop = "shop"
    restaurant = "restaurant"
    other = "other"


class BusinessStatusValues(Enum):
    offline = "offline"
    open = "open"
    busy = "busy"


BusinessKind = business.property("BusinessKind", dryv.Property.enum(BusinessKindValues))
BusinessStatus = business.property("BusinessStatus", dryv.Property.enum(BusinessStatusValues))
ManageBusiness = (
    business.policy("ManageBusiness", custom=True)
    .role(dryv.PolicyRole.AUTHORIZATION)
    .description("The caller may manage the referenced business.")
)


@business_discovery.schema("Business", role=ENTITY)
class Business(Schema):
    id = Field(Id).system()
    name = Field(Text)
    kind = Field(BusinessKind)
    description = Field(Text).optional()
    phone = Field(Text).optional()
    whatsapp = Field(Text).optional()
    latitude = Field(Coordinate)
    longitude = Field(Coordinate)
    status = Field(BusinessStatus).query(filter=dryv.FilterSet.ALL)
    updatedAt = Field(Timestamp).system()

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(
            storage=dryv.Storage("BusinessStore")
            .index(cls.kind, name="by-kind")
            .index(cls.status, name="by-status")
        )


@business_discovery.schema("BusinessHours", role=VALUE)
class BusinessHours(Schema):
    id = Field(Id).system()
    businessId = Field(Id).create_only().query(filter=dryv.FilterSet.ALL)
    day = Field(Text)
    opensAt = Field(Text)
    closesAt = Field(Text)


@business_merchant.schema("BusinessStatusUpdate", role=COMMAND)
class BusinessStatusUpdate(Schema):
    status = Field(BusinessStatus)


BusinessStatusChanged = business.event(
    "BusinessStatusChanged", dryv.Event(payload=Business).role("domain").delivery(dryv.GUARANTEED)
)


class UpdateBusinessInput(dryv.Input):
    businessId = Field(Id)
    update = Field(BusinessStatusUpdate)


UpdateBusinessStatus = business_merchant.operation(
    "UpdateBusinessStatus",
    dryv.Operation(input=UpdateBusinessInput, output=Business)
    .role(dryv.OperationRole.UPDATE)
    .tags("merchant")
    .failures(NotFound)
    .emits(BusinessStatusChanged)
    .authenticated()
    .requires(ManageBusiness),
)
UpdateBusinessStatus.facets(
    dryv.OperationFacets(
        http=dryv.Http.patch("/businesses/{businessId}/status")
        .input(
            UpdateBusinessStatus.input.field(UpdateBusinessInput.businessId),
            dryv.path("businessId"),
        )
        .input(UpdateBusinessStatus.input.field(UpdateBusinessInput.update), dryv.body())
        .output(UpdateBusinessStatus.output, dryv.respond(200))
        .failure(NotFound, status=404)
    )
)

catalog = dryv.Group("CatalogDomain").description(
    "Products, services, pricing and live item availability."
)
catalog_discovery = catalog.feature("Discovery")
catalog_merchant = catalog.feature("Merchant")


class CatalogKindValues(Enum):
    product = "product"
    service = "service"


class AvailabilityValues(Enum):
    available = "available"
    low_stock = "low-stock"
    unavailable = "unavailable"


CatalogKind = catalog.property("CatalogKind", dryv.Property.enum(CatalogKindValues))
AvailabilityStatus = catalog.property("AvailabilityStatus", dryv.Property.enum(AvailabilityValues))


@catalog_discovery.schema("CatalogItem", role=ENTITY)
class CatalogItem(Schema):
    id = Field(Id).system()
    businessId = Field(Id).create_only().query(filter=dryv.FilterSet.ALL)
    kind = Field(CatalogKind).query(filter=dryv.FilterSet.ALL)
    name = Field(Text)
    description = Field(Text).optional()
    price = Field(Money)
    currency = Field(Text)
    discountAmount = Field(Money).optional()
    active = Field(Flag).query(filter=dryv.FilterSet.ALL)

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(
            storage=dryv.Storage("CatalogStore").index(
                cls.businessId, cls.kind, name="by-business-kind"
            )
        )


@catalog_merchant.schema("ItemAvailability", role=VALUE)
class ItemAvailability(Schema):
    id = Field(Id).system()
    itemId = Field(Id).create_only().query(filter=dryv.FilterSet.ALL)
    status = Field(AvailabilityStatus).query(filter=dryv.FilterSet.ALL)
    quantity = Field(Count).optional()
    updatedAt = Field(Timestamp).system()


@catalog_merchant.schema("AvailabilityUpdate", role=COMMAND)
class AvailabilityUpdate(Schema):
    status = Field(AvailabilityStatus)
    quantity = Field(Count).optional()


@catalog_discovery.schema("CatalogList", role=RESPONSE)
class CatalogList(Schema):
    items = Field(CatalogItem).array()


AvailabilityChanged = catalog.event(
    "AvailabilityChanged",
    dryv.Event(payload=ItemAvailability).role("domain").delivery(dryv.GUARANTEED),
)


class ListCatalogInput(dryv.Input):
    businessId = Field(Id)


ListCatalog = catalog_discovery.operation(
    "ListCatalog",
    dryv.Operation(input=ListCatalogInput, output=CatalogList)
    .role(dryv.OperationRole.LIST)
    .tags("public"),
)
ListCatalog.facets(
    dryv.OperationFacets(
        http=dryv.Http.get("/businesses/{businessId}/catalog")
        .input(ListCatalog.input.field(ListCatalogInput.businessId), dryv.path("businessId"))
        .output(ListCatalog.output, dryv.respond(200))
    )
)


class UpdateAvailabilityInput(dryv.Input):
    itemId = Field(Id)
    update = Field(AvailabilityUpdate)


UpdateAvailability = catalog_merchant.operation(
    "UpdateAvailability",
    dryv.Operation(input=UpdateAvailabilityInput, output=ItemAvailability)
    .role(dryv.OperationRole.UPDATE)
    .tags("merchant")
    .failures(NotFound)
    .emits(AvailabilityChanged)
    .authenticated()
    .requires(ManageBusiness),
)
UpdateAvailability.facets(
    dryv.OperationFacets(
        http=dryv.Http.patch("/catalog/{itemId}/availability")
        .input(UpdateAvailability.input.field(UpdateAvailabilityInput.itemId), dryv.path("itemId"))
        .input(UpdateAvailability.input.field(UpdateAvailabilityInput.update), dryv.body())
    )
)

queue = dryv.Group("QueueDomain").description(
    "Business queues and customer positions for service businesses."
)
queue_discovery = queue.feature("Discovery")
queue_merchant = queue.feature("Merchant")


class QueueStatusValues(Enum):
    waiting = "waiting"
    serving = "serving"
    completed = "completed"
    cancelled = "cancelled"


QueueStatus = queue.property("QueueStatus", dryv.Property.enum(QueueStatusValues))


@queue_discovery.schema("QueueEntry", role=ENTITY)
class QueueEntry(Schema):
    id = Field(Id).system()
    businessId = Field(Id).create_only().query(filter=dryv.FilterSet.ALL)
    customerLabel = Field(Text)
    position = Field(Count).system()
    status = Field(QueueStatus).query(filter=dryv.FilterSet.ALL)
    joinedAt = Field(Timestamp).system()

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(
            storage=dryv.Storage("QueueStore").index(
                cls.businessId, cls.status, name="active-queue"
            )
        )


@queue_discovery.schema("JoinQueueRequest", role=REQUEST)
class JoinQueueRequest(Schema):
    customerLabel = Field(Text)


@queue_merchant.schema("AdvanceQueueResult", role=RESPONSE)
class AdvanceQueueResult(Schema):
    entry = Field(QueueEntry).optional()


QueueChanged = queue.event(
    "QueueChanged", dryv.Event(payload=QueueEntry).role("domain").delivery(dryv.GUARANTEED)
)


class JoinQueueInput(dryv.Input):
    businessId = Field(Id)
    request = Field(JoinQueueRequest)


JoinQueue = queue_discovery.operation(
    "JoinQueue",
    dryv.Operation(input=JoinQueueInput, output=QueueEntry)
    .role(dryv.OperationRole.CREATE)
    .tags("public")
    .failures(NotFound, Unavailable)
    .emits(QueueChanged),
)
JoinQueue.facets(
    dryv.OperationFacets(
        http=dryv.Http.post("/businesses/{businessId}/queue")
        .input(JoinQueue.input.field(JoinQueueInput.businessId), dryv.path("businessId"))
        .input(JoinQueue.input.field(JoinQueueInput.request), dryv.body())
        .output(JoinQueue.output, dryv.respond(201))
    )
)


class AdvanceQueueInput(dryv.Input):
    businessId = Field(Id)


AdvanceQueue = queue_merchant.operation(
    "AdvanceQueue",
    dryv.Operation(input=AdvanceQueueInput, output=AdvanceQueueResult)
    .role(dryv.OperationRole.ACTION)
    .tags("merchant")
    .failures(NotFound)
    .emits(QueueChanged)
    .authenticated()
    .requires(ManageBusiness),
)
AdvanceQueue.facets(
    dryv.OperationFacets(
        http=dryv.Http.post("/businesses/{businessId}/queue/advance").input(
            AdvanceQueue.input.field(AdvanceQueueInput.businessId), dryv.path("businessId")
        )
    )
)

commerce = (
    dryv.Group("CommerceDomain")
    .description("Carts and customer purchase flow.")
    .facets(dryv.GroupFacets(storage=dryv.StorageScope(namespace="commerce")))
)
commerce_cart = commerce.feature("Commerce")


class CartStatusValues(Enum):
    active = "active"
    submitted = "submitted"
    cancelled = "cancelled"


CartStatus = commerce.property("CartStatus", dryv.Property.enum(CartStatusValues))


class Quantity(dryv.Composite):
    quantity = Field(Count)


QuantityValue = commerce.property("Quantity", dryv.Property.composite(Quantity))


class QuantityCheck(dryv.Context):
    value = dryv.slot(QuantityValue)


QuantityPositive = commerce.expression(
    "QuantityPositive",
    contexts=QuantityCheck,
    build=lambda context: dryv.expression.greater_than(
        context.field(QuantityCheck.value).field(Quantity.quantity), dryv.expression.value(0)
    ),
)


@commerce_cart.schema("Cart", role=ENTITY)
class Cart(Schema):
    id = Field(Id).system()
    businessId = Field(Id).create_only()
    status = Field(CartStatus).query(filter=(dryv.Filter.EQUAL, dryv.Filter.IN))
    totalAmount = Field(Money).system()
    createdAt = Field(Timestamp).system()

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(storage=dryv.Storage("CartStore"))


@commerce_cart.schema("CartItem", role=ENTITY)
class CartItem(Schema):
    id = Field(Id).system()
    cartId = Field(Id).create_only().query(filter=(dryv.Filter.CONTAINS,))
    itemId = Field(Id).create_only()
    quantity = Field(Count)
    unitPrice = Field(Money).system()

    @classmethod
    def invariants(cls) -> tuple[Invariant, ...]:
        return (
            Invariant("quantityPositive", QuantityPositive, message="Quantity must be at least 1"),
        )

    @classmethod
    def facets(cls) -> dryv.SchemaFacets:
        return dryv.SchemaFacets(
            storage=dryv.Storage("CartItemStore").index(cls.cartId, name="by-cart")
        )


@commerce_cart.schema("AddCartItemRequest", role=REQUEST)
class AddCartItemRequest(Schema):
    itemId = Field(Id)
    quantity = Field(Count)

    @classmethod
    def invariants(cls) -> tuple[Invariant, ...]:
        return (
            Invariant("quantityPositive", QuantityPositive, message="Quantity must be at least 1"),
        )


CartSubmitted = commerce.event(
    "CartSubmitted", dryv.Event(payload=Cart).role("domain").delivery(dryv.GUARANTEED)
)


class AddCartInput(dryv.Input):
    cartId = Field(Id)
    request = Field(AddCartItemRequest)


AddCartItem = commerce_cart.operation(
    "AddCartItem",
    dryv.Operation(input=AddCartInput, output=Cart)
    .role(dryv.OperationRole.ACTION)
    .tags("public")
    .failures(NotFound, Unavailable),
)
AddCartItem.facets(
    dryv.OperationFacets(
        http=dryv.Http.post("/carts/{cartId}/items")
        .input(AddCartItem.input.field(AddCartInput.cartId), dryv.path("cartId"))
        .input(AddCartItem.input.field(AddCartInput.request), dryv.body())
        .output(AddCartItem.output, dryv.respond(200))
    )
)


class CheckoutInput(dryv.Input):
    cartId = Field(Id)


CheckoutCart = commerce_cart.operation(
    "CheckoutCart",
    dryv.Operation(input=CheckoutInput, output=Cart)
    .role(dryv.OperationRole.ACTION)
    .tags("public")
    .failures(NotFound, Unavailable)
    .emits(CartSubmitted),
)
CheckoutCart.facets(
    dryv.OperationFacets(
        http=dryv.Http.post("/carts/{cartId}/checkout")
        .input(CheckoutCart.input.field(CheckoutInput.cartId), dryv.path("cartId"))
        .output(CheckoutCart.output, dryv.respond(200))
    )
)


class CheckoutPorts(dryv.Ports):
    cartId = dryv.Port(Id)
    request = dryv.Port(AddCartItemRequest)


CheckoutFlow = dryv.Workflow(inputs=CheckoutPorts).role("process")
add_item = dryv.Call(AddCartItem).input(
    AddCartItem.input.field(AddCartInput.cartId), CheckoutFlow.input(CheckoutPorts.cartId)
)
add_item.input(
    AddCartItem.input.field(AddCartInput.request), CheckoutFlow.input(CheckoutPorts.request)
)
checkout = dryv.Call(CheckoutCart).input(
    CheckoutCart.input.field(CheckoutInput.cartId), CheckoutFlow.input(CheckoutPorts.cartId)
)
CheckoutFlow.step("addItem", add_item).step("checkout", checkout).start(add_item).transition(
    add_item, checkout
)
commerce_cart.workflow("CheckoutWorkflow", CheckoutFlow)

discovery = dryv.Group("DiscoveryDomain").description(
    "Anonymous customer discovery and public business presentation."
)
discovery_feature = discovery.feature("Discovery")


@discovery_feature.schema("DiscoverBusinessesRequest", role=QUERY)
class DiscoverBusinessesRequest(Schema):
    query = Field(Text).optional()


@discovery_feature.schema("DiscoverBusinessesResult", role=RESPONSE)
class DiscoverBusinessesResult(Schema):
    businesses = Field(Business).array()


class DiscoverInput(dryv.Input):
    query = Field(DiscoverBusinessesRequest)


DiscoverBusinesses = discovery_feature.operation(
    "DiscoverBusinesses",
    dryv.Operation(input=DiscoverInput, output=DiscoverBusinessesResult)
    .role(dryv.OperationRole.SEARCH)
    .tags("public"),
)
DiscoverBusinesses.facets(
    dryv.OperationFacets(
        http=dryv.Http.get("/businesses")
        .input(DiscoverBusinesses.input.field(DiscoverInput.query), dryv.query_object())
        .output(DiscoverBusinesses.output, dryv.respond(200))
    )
)


class GetBusinessInput(dryv.Input):
    businessId = Field(Id)


GetBusiness = discovery_feature.operation(
    "GetBusiness",
    dryv.Operation(input=GetBusinessInput, output=Business)
    .role(dryv.OperationRole.DETAIL)
    .tags("public")
    .failures(NotFound),
)
GetBusiness.facets(
    dryv.OperationFacets(
        http=dryv.Http.get("/businesses/{businessId}")
        .input(GetBusiness.input.field(GetBusinessInput.businessId), dryv.path("businessId"))
        .output(GetBusiness.output, dryv.respond(200))
        .failure(NotFound, status=404)
    )
)
DiscoveryView = discovery_feature.view(
    "DiscoveryView",
    dryv.View()
    .role("search")
    .part(
        "results",
        dryv.Present(DiscoverBusinesses.output).select(DiscoverBusinessesResult.businesses),
    )
    .part("catalog", dryv.Present(ListCatalog.output).select(CatalogList.items))
    .part("queue", dryv.Present(JoinQueue.output)),
)

experience = dryv.Group("experience").description(
    "Catalog application composition. Features live in their domain groups."
)
Web = experience.surface("Web", dryv.Surface("web"))
DiscoveryView.presentation("web", Web)
experience.application("CatalogApplication").surfaces(Web)

app = dryv.App("catalog").groups(shared, business, catalog, queue, commerce, discovery, experience)
