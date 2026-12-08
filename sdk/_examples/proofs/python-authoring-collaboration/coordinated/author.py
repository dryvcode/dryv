"""Same canonical meaning as projects/coordinated/contracts/main.ts."""

from authoring_preview.app import App, Project
from authoring_preview.context import expression
from authoring_preview.group import Group
from authoring_preview.group import helpers as gh
from authoring_preview.operation import Input, Operation
from authoring_preview.property import Property
from authoring_preview.schema import Field, Relation, Resolver, Schema, relation
from authoring_preview.schema import helpers as sh
from authoring_preview.schema.purpose import CREATE
from authoring_preview.schema.role import ENTITY
from authoring_preview.storage import Storage
from authoring_preview.store import Store, Stores


class Databases(Stores):
    main = Store("main")
    operations = Store("operations")


database = App("database")
api = App("api")
web = App("web")
domain = Group("domain").facets(
    gh.Facets(storage=gh.Storage(store=Databases.main, namespace="domain"))
)
operational = Group("operational").facets(
    gh.Facets(storage=gh.Storage(store=Databases.operations, namespace="operational"))
)
Id = domain.property("Id", Property.string.uuid())
Name = domain.property("Name", Property.string())


@domain.schema("Customer", role=ENTITY)
class Customer(Schema):
    id = Field(Id).system()
    name = Field(Name)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("customers").identity(cls.id))


@domain.schema("Order", role=ENTITY)
class Order(Schema):
    id = Field(Id).system()
    customerId = Field(Id)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("orders").identity(cls.id))

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (relation(cls.customerId, Customer.id),)


@domain.projection("CustomerRequest", source=Customer, purpose=CREATE)
class CustomerRequest(Schema):
    name = Field.project(Customer.name)


Allowed = domain.expression("Allowed", expression.value(True))
Authorized = domain.policy("Authorized", rule=Allowed)
CreateOrder = domain.operation(
    "CreateOrder", Operation(input=CustomerRequest, output=Order).requires(Authorized)
)


class CustomerInput(Input):
    id = Field(Id)


ResolveCustomer = domain.operation(
    "ResolveCustomer", Operation(input=CustomerInput, output=Customer)
)


@operational.schema("Publication", role=ENTITY)
class Publication(Schema):
    id = Field(Id).system()
    customerId = Field(Id)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("publications").identity(cls.id))

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (
            relation(
                cls.customerId,
                Customer.id,
                enforcement="reference",
                resolver=Resolver(database, ResolveCustomer),
            ),
        )


database.groups(domain, operational).provides(CreateOrder, ResolveCustomer)
database.access_store(Databases.main, write=True).access_store(Databases.operations, write=True)
api.groups(domain, Group("api.interfaces")).provides(CreateOrder).consumes(database, CreateOrder)
web.groups(domain).consumes(api, CreateOrder)
project = Project("coordinated").stores(Databases).apps(database, api, web)
