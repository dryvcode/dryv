"""Whole projection values retain identity without invented Python field attributes."""

from dryv.author import dryv
from dryv.author.access import StoreAccess

domain = dryv.Group("projectionflow")
text = domain.property("Text", dryv.Property.string())


class Database(dryv.Stores):
    main = dryv.Store("main")


@domain.schema("Item")
class Item(dryv.Schema):
    name = dryv.Field(text)


selected = domain.projection(
    "Selected",
    dryv.Projection(Item).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Item.name),
)
echo = domain.operation(
    "Echo",
    dryv.Operation(input=selected, output=selected).effects(
        reads=True, transaction=dryv.Participation.PARTICIPANT
    ),
)


def forward(tx: dryv.Transaction[dryv.Schema]) -> dryv.Result[dryv.Schema]:
    return dryv.result(selected, tx.call("echo", echo, tx.input))


domain.transaction("Forward", input=selected, output=selected, steps=forward)
app = (
    dryv.App("projectionflow")
    .groups(domain)
    .stores(Database)
    .provides(echo)
    .access(StoreAccess(read=True))
)
