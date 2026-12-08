"""Declared model for the intentionally invalid deeper-assignment typing case."""

from dryv.author import dryv

domain = dryv.Group("inputpathlimit")
Text = domain.property("Text", dryv.Property.string())


@domain.schema("Address")
class Address(dryv.Schema):
    city = dryv.Field(Text)


@domain.schema("Request")
class Request(dryv.Schema):
    address = dryv.Field(Address)


Probe = domain.operation("Probe", dryv.Operation(input=Request))
app = dryv.App("inputpathlimit").groups(domain)
