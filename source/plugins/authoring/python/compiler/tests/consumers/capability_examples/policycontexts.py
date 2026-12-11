"""Policy rule inputs and implementation-provided values are separate contracts."""

from dryv.author import dryv
from dryv.author.policy.role import AUTHORIZATION

domain = dryv.Group("policycontexts")
Id = domain.property("Id", dryv.Property.string.uuid())
Flag = domain.property("Flag", dryv.Property.boolean())


@domain.schema("Request")
class Request(dryv.Schema):
    user = dryv.Field(Id)


@domain.schema("Actor")
class Actor(dryv.Schema):
    id = dryv.Field(Id)


class Required(dryv.Context):
    request = dryv.slot(Request)
    enabled = dryv.slot(Flag)


class Provided(dryv.Context):
    actor = dryv.slot(Actor)
    id = dryv.slot(Id)


Enabled = domain.expression(
    "Enabled", contexts=Required, build=lambda context: context.field(Required.enabled)
)
Manage = (
    domain.policy("Manage", requires=Required, provides=Provided, rule=Enabled)
    .role(AUTHORIZATION)
    .description("Requires caller context and exposes implementation-provided actor values")
)
# These are contracts. No policy implementation or authorization grant is supplied here.
app = dryv.App("policycontexts").groups(domain)
