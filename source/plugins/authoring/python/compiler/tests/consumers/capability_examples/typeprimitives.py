"""Pure primitive type nodes, explicit omission and field-local usage declarations."""

from dryv.author import dryv
from dryv.author.type import Parameter, Type

domain = dryv.Group("typeprimitives")
Item = Parameter("Item")
Envelope = domain.generic(
    "Envelope",
    parameters=(Item,),
    body=Type.object(
        {
            "text": Type.string(),
            "number": Type.number(),
            "enabled": Type.boolean(),
            "item": Type.parameter(Item),
            "history": Type.parameter(Item).nullable().array(),
        },
        optional=("history",),
    ),
)
Text = domain.property("Text", dryv.Property.string())
Applied = domain.property("Applied", Envelope.apply(Type.ref(Text)))


@domain.schema("Input")
class Input(dryv.Schema):
    text = dryv.Field(Text)
    omitted = dryv.Field(Text).optional()
    required = dryv.Field(Text).optional().required()
    defaulted = dryv.Field(Text).nullable().default(None)


app = dryv.App("typeprimitives").groups(domain)
