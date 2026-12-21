"""Same canonical meaning as fixtures/coordinated/main.ts."""

from dryv.author.access import AppAccess, StoreAccess
from dryv.author.app import App, Project
from dryv.author.context import expression
from dryv.author.group import Group
from dryv.author.group import helpers as gh
from dryv.author.operation import Input
from dryv.author.operation import OperationValue as Operation
from dryv.author.property import Property
from dryv.author.schema import Field, Relation, Resolver, Schema, relation
from dryv.author.schema import helpers as sh
from dryv.author.schema.purpose import CREATE
from dryv.author.schema.role import ENTITY
from dryv.author.storage import Storage
from dryv.author.store import Store, Stores


class Databases(Stores):
    main = Store("main")
    operations = Store("operations")


database = App("database")
api = App("api")
web = App("web")
domain = Group("domain")
domain.scope.storage(gh.Storage(store=Databases.main, namespace="domain"))
operational = Group("operational")
operational.scope.storage(gh.Storage(store=Databases.operations, namespace="operational"))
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
database.access(StoreAccess(Databases.main, read=True, write=True)).access(
    StoreAccess(Databases.operations, read=True, write=True)
)
api.groups(domain, Group("api.interfaces")).provides(CreateOrder).access(
    AppAccess(database, operations=(CreateOrder,))
)
web.groups(domain).access(AppAccess(api, operations=(CreateOrder,)))
project = Project("coordinated").stores(Databases).apps(database, api, web)
