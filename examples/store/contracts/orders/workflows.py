"""What happens around an order: events, a workflow and a schedule.

DECLARATION ONLY. These statements describe intent and are validated and stored in the
canonical contract, but neither pack used here generates anything from them: no event is
published, no workflow runs and no timer fires. A pack for a job queue could consume them.
"""

# The authoring entry point.
from dryv.author import dryv

# Declares an operation.
from dryv.author.operation import OperationValue as Operation

# Declares a timetable.
from dryv.author.schedule import Daily, Schedule

# Declares a schema field.
from dryv.author.schema import Field, Schema

# The workflow building blocks: call an operation, wait for an event, name the ports.
from dryv.author.workflow import Call, Port, Ports, Wait, Workflow

# The group of orders.
from orders.schemas import orders

# Shared identifier type.
from shared.values import Id


# The smallest thing worth passing around: which order.
@orders.schema("OrderReference", role=dryv.SchemaRole.EVENT)
class OrderReference(Schema):
    # The order's id.
    orderId = Field(Id)


# An event: "an order was placed". Declaration only.
OrderPlaced = orders.event(
    "OrderPlaced", dryv.Event(payload=OrderReference).delivery(dryv.GUARANTEED)
)

# An event: "an order left the warehouse". Declaration only.
OrderShipped = orders.event(
    "OrderShipped", dryv.Event(payload=OrderReference).delivery(dryv.GUARANTEED)
)

# A step with no HTTP route: tell the warehouse. Nobody implements it in this example.
NotifyWarehouse = orders.operation("NotifyWarehouse", Operation(input=OrderReference))

# A second step: tell the customer. Also not implemented.
NotifyCustomer = orders.operation("NotifyCustomer", Operation(input=OrderReference))


# The values a fulfilment run is started with.
class FulfilmentInput(Ports):
    # The order to fulfil.
    order = Port(OrderReference)


# An empty workflow with that input.
Fulfilment = Workflow(inputs=FulfilmentInput)

# Shorthand for "the order this run is about".
order = Fulfilment.input(FulfilmentInput.order)

# Step 1: call NotifyWarehouse with the order.
tell_warehouse = Call(NotifyWarehouse).input(NotifyWarehouse.input, order)

# Step 2: wait up to three days for the OrderShipped event of this same order.
await_shipment = Wait(OrderShipped, timeout=3 * 24 * 3600).match(
    OrderReference.orderId, order.field(OrderReference.orderId)
)

# Step 3: call NotifyCustomer.
tell_customer = Call(NotifyCustomer).input(NotifyCustomer.input, order)

# Register the three steps under names.
Fulfilment.step("warehouse", tell_warehouse).step("shipment", await_shipment).step(
    "customer", tell_customer
)

# Run them in that order.
Fulfilment.start(tell_warehouse).transition(tell_warehouse, await_shipment).transition(
    await_shipment, tell_customer
)

# Publish the workflow as "orders.Fulfilment".
orders.workflow("Fulfilment", Fulfilment)

# An operation meant to run on a timer.
ReportUnshippedOrders = orders.operation("ReportUnshippedOrders", Operation())

# Every day at 08:00 Nairobi time. Declaration only: nothing here schedules it.
ReportUnshippedOrders.facets(
    dryv.OperationFacets(schedule=Schedule(Daily(8, 0, "Africa/Nairobi")))
)
