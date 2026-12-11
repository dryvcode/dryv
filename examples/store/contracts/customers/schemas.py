"""People, and the safe view of them that leaves the server."""

# The authoring entry point.
from dryv.author import dryv

# Schema building blocks.
from dryv.author.schema import Field, Schema

# Extra meaning for a schema.
from dryv.author.schema import helpers as sh

# `READ` says a projection is a view meant for reading.
from dryv.author.schema.purpose import READ

# Marks a schema as a table.
from dryv.author.storage import Storage

# The group declared beside the policies.
from customers.policies import customers

# Shared values.
from shared.values import Description, Email, Id, Name, Role


# A person who can sign in. This is what is stored.
@customers.schema("Customer", role=dryv.SchemaRole.ENTITY)
class Customer(Schema):
    # The primary key (see `facets`).
    id = Field(Id).system()
    # Display name.
    name = Field(Name)
    # E-mail address; unique.
    email = Field(Email)
    # Customer or staff.
    role = Field(Role)
    # A private note written by staff. It must never be sent to the customer, which is
    # why responses use the projection below instead of this schema.
    staffNote = Field(Description).nullable()

    # How a customer is stored.
    @classmethod
    def facets(cls) -> sh.Facets:
        # Table "customers", keyed by id, with a unique e-mail.
        return sh.Facets(
            storage=Storage("customers").identity(cls.id).unique(cls.email)
        )


# A projection: a new schema made of chosen fields of another. The field types and rules
# come from Customer, so they cannot drift. `staffNote` is simply not picked.
@customers.projection("CustomerProfile", source=Customer, purpose=READ)
class CustomerProfile(Schema):
    # Taken from Customer.id.
    id = Field.project(Customer.id)
    # Taken from Customer.name.
    name = Field.project(Customer.name)
    # Taken from Customer.email.
    email = Field.project(Customer.email)
    # Taken from Customer.role; the web page uses it to show staff tools.
    role = Field.project(Customer.role)
