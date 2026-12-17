"""Public schema and projection declarations, independently of IR verification."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import SchemaState
from dryv.author.schema import helpers as sh


def test_schema_and_projection_registration_support_explicit_example_metadata() -> None:
    group = dryv.Group("schema_metadata")
    text = group.property("Text", dryv.Property.string())

    @group.schema("User", examples=({"name": "Ada"},), description="A user", tags=("public",))
    class User(dryv.Schema):
        name = dryv.Field(text)

    @group.projection(
        "View",
        source=User,
        purpose=dryv.ProjectionPurpose.READ,
        examples=({"label": "Ada"},),
        description="A view",
        tags=("read",),
    )
    class View(dryv.Schema):
        label = dryv.Field.project(User.name)

    group.projection(
        "Builder",
        dryv.Projection(User).purpose(dryv.ProjectionPurpose.READ).pick(User.name),
        examples=({"name": "Grace"},),
        description="A builder view",
        tags=("read",),
    )
    states = {
        item.name: item.state
        for item in dryv.App("metadata").groups(group).snapshot().declarations
        if isinstance(item.state, SchemaState)
    }
    assert states["User"].examples == ({"name": "Ada"},)
    assert states["View"].examples == ({"label": "Ada"},)
    assert states["Builder"].examples == ({"name": "Grace"},)
    assert states["Builder"].description == "A builder view"


def test_projection_array_overrides_use_author_configuration_not_serialized_state() -> None:
    group = dryv.Group("projection_array")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Source")
    class Source(dryv.Schema):
        title = dryv.Field(text).nullable()
        labels = dryv.Field(text).array()

    group.projection(
        "Array",
        dryv.Projection(Source)
        .purpose(dryv.ProjectionPurpose.CUSTOM)
        .pick(Source.title)
        .usage(Source.title, array=sh.Array(min=1, max=3)),
    )
    group.projection(
        "Scalar",
        dryv.Projection(Source)
        .purpose(dryv.ProjectionPurpose.CUSTOM)
        .pick(Source.labels)
        .usage(Source.labels, array=False),
    )
    states = {
        item.name: item.state
        for item in dryv.App("projection_array").groups(group).snapshot().declarations
        if isinstance(item.state, SchemaState)
    }
    array = states["Array"].projection
    scalar = states["Scalar"].projection
    assert array is not None and scalar is not None
    assert array.usage["title"].array is not None and array.usage["title"].array is not False
    assert array.usage["title"].array.min == 1
    assert scalar.usage["labels"].array is False


def test_builder_projection_is_a_field_target_with_opaque_whole_value_forwarding() -> None:
    group = dryv.Group("projection_fields")
    text = group.property("Text", dryv.Property.string())

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @group.schema("Source")
    class Source(dryv.Schema):
        title = dryv.Field(text)

    projected = group.projection(
        "Selected", dryv.Projection(Source).purpose(dryv.ProjectionPurpose.READ).pick(Source.title)
    )

    @group.schema("Envelope")
    class Envelope(dryv.Schema):
        selected = dryv.Field(projected)

    def forward(tx: dryv.Transaction[Envelope]) -> dryv.Result[dryv.Schema]:
        value = tx.input.field(Envelope.selected)
        with pytest.raises(dryv.AuthoringError, match="inferred fields"):
            value.field(Source.title)
        return dryv.result(projected, value)

    group.transaction("Forward", input=Envelope, output=projected, steps=forward, read_only=True)
    assert dryv.App("projection_fields").groups(group).stores(Database).snapshot()


def test_invalid_schema_metadata_does_not_claim_the_registration_name() -> None:
    group = dryv.Group("metadata_recovery")
    text = group.property("Text", dryv.Property.string())
    with pytest.raises(dryv.AuthoringError, match="description"):
        group.schema("User", description=" ")

    @group.schema("User", description="A valid registration")
    class User(dryv.Schema):
        name = dryv.Field(text)

    assert dryv.App("metadata_recovery").groups(group).snapshot()


def test_schema_example_literals_are_detached_from_caller_mutations() -> None:
    group = dryv.Group("metadata_copy")
    text = group.property("Text", dryv.Property.string())
    example = {"name": "Ada"}

    @group.schema("User", examples=(example,))
    class User(dryv.Schema):
        name = dryv.Field(text)

    example["name"] = "Changed"
    state = next(
        item.state
        for item in dryv.App("metadata_copy").groups(group).snapshot().declarations
        if item.name == "User"
    )
    assert isinstance(state, SchemaState)
    assert state.examples == ({"name": "Ada"},)


def test_forward_projection_fields_preserve_the_registered_target() -> None:
    group = dryv.Group("forward_projection")
    text = group.property("Text", dryv.Property.string())

    @group.schema("User")
    class User(dryv.Schema):
        name = dryv.Field(text)

    @group.schema("Envelope")
    class Envelope(dryv.Schema):
        selected: dryv.Field[dryv.Schema] = dryv.Field(lambda: selected)

    selected: dryv.ProjectionSchema = group.projection(
        "Selected", dryv.Projection(User).purpose(dryv.ProjectionPurpose.READ).pick(User.name)
    )
    state = next(
        item.state
        for item in dryv.App("forward_projection").groups(group).snapshot().declarations
        if item.name == "Envelope"
    )
    assert isinstance(state, SchemaState)
    assert state.fields["selected"].ref is not None
    assert state.fields["selected"].ref.kind == "schema"


@pytest.mark.parametrize("values", [{"min": -1}, {"min": 3, "max": 1}, {"exact": 2, "min": 1}])
def test_projection_array_config_rejects_invalid_bounds(values: dict[str, int]) -> None:
    with pytest.raises(dryv.AuthoringError):
        sh.Array(**values)


def test_query_result_selection_uses_read_shape_members() -> None:
    group = dryv.Group("query_selection")
    text = group.property("Text", dryv.Property.string())

    @group.schema("User")
    class User(dryv.Schema):
        name = dryv.Field(text)

    @group.schema("Task")
    class Task(dryv.Schema):
        title = dryv.Field(text)
        user_id = dryv.Field(text)

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.user_id, User.name),)

    @dryv.shape(source=User)
    class UserView(dryv.Shape):
        name = dryv.column(User.name)

    @dryv.shape(source=Task)
    class TaskView(dryv.Shape):
        title = dryv.column(Task.title)
        owner = dryv.related(Task.user_id, UserView)

    tasks = group.read("Tasks", dryv.Read(Task).most(100).select(TaskView))

    @group.schema("Owners", query=tasks, selection=(TaskView.owner,))
    class Owners(dryv.Schema):
        pass

    state = next(
        item.state
        for item in dryv.App("query_selection").groups(group).snapshot().declarations
        if item.name == "Owners"
    )
    assert isinstance(state, SchemaState) and state.from_query is not None
    assert state.from_query.selection_path == ("owner",)

    @group.schema("Bad", query=tasks, selection=(TaskView.title,))
    class Bad(dryv.Schema):
        pass

    with pytest.raises(dryv.AuthoringError, match="structured"):
        dryv.App("query_selection").groups(group).snapshot()


def test_query_result_selection_tracks_read_reconfiguration_and_recovers_after_failure() -> None:
    group = dryv.Group("query_recovery")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Address")
    class Address(dryv.Schema):
        street = dryv.Field(text)

    @group.schema("User")
    class User(dryv.Schema):
        address = dryv.Field(Address)
        label = dryv.Field(text)

    definition = dryv.Read(User).most(100).select(User.address)
    query = group.read("Users", definition)

    @group.schema("AddressResult", query=query, selection=(User.address,))
    class AddressResult(dryv.Schema):
        pass

    app = dryv.App("query_recovery").groups(group)
    first = app.snapshot()
    definition.select(User.label)
    with pytest.raises(dryv.AuthoringError, match="not selected"):
        app.snapshot()
    definition.select(User.address)
    assert first == app.snapshot()


def test_query_result_selection_rejects_members_from_another_shape() -> None:
    group = dryv.Group("query_ownership")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Address")
    class Address(dryv.Schema):
        street = dryv.Field(text)

    @group.schema("User")
    class User(dryv.Schema):
        address = dryv.Field(Address)

    @dryv.shape(source=User)
    class First(dryv.Shape):
        address = dryv.column(User.address)

    @dryv.shape(source=User)
    class Other(dryv.Shape):
        address = dryv.column(User.address)

    users = group.read("Users", dryv.Read(User).most(100).select(First))

    @group.schema("Invalid", query=users, selection=(Other.address,))
    class Invalid(dryv.Schema):
        pass

    with pytest.raises(dryv.AuthoringError, match="different read shape"):
        dryv.App("query_ownership").groups(group).snapshot()


def test_projection_schema_handles_are_valid_property_and_type_targets() -> None:
    from dryv.author.type import Parameter, Type

    group = dryv.Group("projection_types")
    text = group.property("Text", dryv.Property.string())

    @group.schema("User")
    class User(dryv.Schema):
        name = dryv.Field(text)

    picked = group.projection(
        "Picked", dryv.Projection(User).purpose(dryv.ProjectionPurpose.READ).pick(User.name)
    )
    group.property("Record", dryv.Property.record(text, picked))
    group.property("Single", dryv.Property.tuple(picked))
    group.property("First", dryv.Property.tuple(picked, text))
    group.property("Second", dryv.Property.tuple(text, picked))
    group.property("Both", dryv.Property.tuple(picked, picked))
    group.property("Many", dryv.Property.tuple(picked, text, picked))
    item = Parameter("Item")
    container = group.generic(
        "Container", parameters=(item,), body=Type.tuple(Type.ref(picked), Type.parameter(item))
    )
    group.property("Applied", container.apply(Type.ref(text)))
    assert dryv.App("projection_types").groups(group).snapshot()
