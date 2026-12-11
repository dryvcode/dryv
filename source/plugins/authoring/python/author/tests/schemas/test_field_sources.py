"""Public field configuration must survive deferred, fresh authoring capture."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import SchemaState
from dryv.author.schema import Source


def test_field_sources_use_output_ports_and_typed_input_fields() -> None:
    domain = dryv.Group("sources")
    text = domain.property("Text", dryv.Property.string())

    class LookupInput(dryv.Input):
        value = dryv.Field(text)

    lookup = domain.operation("Lookup", dryv.Operation(input=LookupInput, output=text))

    @domain.schema("Filter")
    class Filter(dryv.Schema):
        status = dryv.Field(text).sources(
            resolver=Source.resolve(lookup.output).input(
                lookup.input.field(LookupInput.value),
                Source.current(),
            ),
            choices=Source.options(lookup.output).input(
                lookup.input.field(LookupInput.value),
                lambda: Filter.other,
            ),
        )
        other = dryv.Field(text)

    app = dryv.App("sources").groups(domain)
    first = next(item.state for item in app.snapshot().declarations if item.name == "Filter")
    assert isinstance(first, SchemaState)
    sources = first.fields["status"].sources
    assert sources is not None and set(sources) == {"resolver", "choices"}
    assert sources["resolver"].purpose == "resolve"
    assert sources["resolver"].inputs is not None
    assert sources["resolver"].inputs[0].source.kind == "value"
    assert sources["choices"].inputs is not None
    assert sources["choices"].inputs[0].source.kind == "field"
    second = next(item.state for item in app.snapshot().declarations if item.name == "Filter")
    assert first == second


def test_source_bindings_reject_other_operations_and_duplicate_inputs() -> None:
    domain = dryv.Group("ownership")
    text = domain.property("Text", dryv.Property.string())

    class Input(dryv.Input):
        value = dryv.Field(text)

    first = domain.operation("First", dryv.Operation(input=Input, output=text))
    second = domain.operation("Second", dryv.Operation(input=Input, output=text))
    source = Source.value(first.output)
    with pytest.raises(dryv.AuthoringError, match="different operation"):
        source.input(second.input.field(Input.value), Source.current())
    bound = source.input(first.input.field(Input.value), Source.current())
    with pytest.raises(dryv.AuthoringError, match="already bound"):
        bound.input(first.input.field(Input.value), Source.current())
    # Bindings return new declarations; the reusable source is still unbound.
    source.input(first.input.field(Input.value), Source.current())


def test_related_fields_can_reference_later_schemas_before_array_modifiers() -> None:
    domain = dryv.Group("reverse")
    identifier = domain.property("Id", dryv.Property.string.uuid())

    @domain.schema("User")
    class User(dryv.Schema):
        id = dryv.Field(identifier)
        tasks = dryv.Field(lambda: Task).related(via=lambda: Task.owner_id).array()

    @domain.schema("Task")
    class Task(dryv.Schema):
        id = dryv.Field(identifier)
        owner_id = dryv.Field(identifier)

        @classmethod
        def relations(cls) -> tuple[dryv.Relation, ...]:
            return (dryv.relation(cls.owner_id, User.id),)

    states = dryv.App("reverse").groups(domain).snapshot().declarations
    user = next(item.state for item in states if item.name == "User")
    assert isinstance(user, SchemaState)
    assert user.fields["tasks"].related is not None
    assert user.fields["tasks"].related.via.field == "owner_id"
    assert user.fields["tasks"].array is not None


def test_source_can_reference_an_operation_declared_after_its_schema() -> None:
    domain = dryv.Group("forward_source")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("User")
    class User(dryv.Schema):
        name = dryv.Field(text).sources(resolver=lambda: Source.resolve(lookup.output))

    lookup = domain.operation("Lookup", dryv.Operation(output=User))
    app = dryv.App("forward_source").groups(domain)
    assert next(item for item in app.snapshot().declarations if item.name == "User")


def test_failed_source_capture_recovers_and_does_not_retain_prior_configuration() -> None:
    from collections.abc import Callable

    domain = dryv.Group("recover")
    text = domain.property("Text", dryv.Property.string())
    lookup = domain.operation("Lookup", dryv.Operation(output=text))
    ready = False
    purpose = "value"

    def configure() -> Source:
        if not ready:
            raise dryv.AuthoringError("Not ready")
        return Source.value(lookup.output) if purpose == "value" else Source.options(lookup.output)

    @domain.schema("Filter")
    class Filter(dryv.Schema):
        status = dryv.Field(text).sources(configured=configure)

    capture: Callable[[], object] = dryv.App("recover").groups(domain).snapshot
    with pytest.raises(dryv.AuthoringError, match="Not ready"):
        capture()
    ready = True
    first = next(
        item.state
        for item in dryv.App("recover").groups(domain).snapshot().declarations
        if item.name == "Filter"
    )
    purpose = "options"
    second = next(
        item.state
        for item in dryv.App("recover").groups(domain).snapshot().declarations
        if item.name == "Filter"
    )
    assert isinstance(first, SchemaState) and isinstance(second, SchemaState)
    assert first.fields["status"].sources is not None
    assert second.fields["status"].sources is not None
    assert first.fields["status"].sources["configured"].purpose == "value"
    assert second.fields["status"].sources["configured"].purpose == "options"


def test_uncomposed_source_operation_is_rejected_by_capture() -> None:
    domain = dryv.Group("local")
    external = dryv.Group("external")
    text = domain.property("Text", dryv.Property.string())
    lookup = external.operation("Lookup", dryv.Operation(output=text))

    @domain.schema("Filter")
    class Filter(dryv.Schema):
        status = dryv.Field(text).sources(options=Source.options(lookup.output))

    with pytest.raises(dryv.AuthoringError, match="not reachable"):
        dryv.App("local").groups(domain).snapshot()


def test_deferred_relationship_is_an_explicit_plain_field_contract() -> None:
    domain = dryv.Group("deferred")
    identifier = domain.property("Id", dryv.Property.string.uuid())

    @domain.schema("Import")
    class Import(dryv.Schema):
        user_id = dryv.Field(identifier).defer(
            "external.User.id", reason="External contract pending"
        )

    state = next(
        item.state
        for item in dryv.App("deferred").groups(domain).snapshot().declarations
        if item.name == "Import"
    )
    assert isinstance(state, SchemaState)
    field = state.fields["user_id"]
    assert field.relation is None
    assert field.related is None
    assert field.deferred_relation is not None
    assert field.deferred_relation.target == "external.User.id"
    assert field.deferred_relation.reason == "External contract pending"


def test_related_and_deferred_contracts_cannot_share_a_field() -> None:
    domain = dryv.Group("exclusive")
    identifier = domain.property("Id", dryv.Property.string.uuid())

    @domain.schema("User")
    class User(dryv.Schema):
        id = dryv.Field(identifier)

    @domain.schema("Other")
    class Other(dryv.Schema):
        user = dryv.Field(User).related(via=User.id).defer("external.User.id", reason="Pending")

    with pytest.raises(dryv.AuthoringError, match="cannot combine"):
        dryv.App("exclusive").groups(domain).snapshot()


@pytest.mark.parametrize("target,reason", [("User", "Pending"), ("User.id", " ")])
def test_deferred_relationships_require_an_explicit_field_target_and_reason(
    target: str, reason: str
) -> None:
    domain = dryv.Group("invalid_deferred")
    identifier = domain.property("Id", dryv.Property.string.uuid())
    with pytest.raises(dryv.AuthoringError):
        dryv.Field(identifier).defer(target, reason=reason)


def test_source_configuration_is_local_to_fresh_field_specifications() -> None:
    domain = dryv.Group("fresh_fields")
    text = domain.property("Text", dryv.Property.string())
    operation = domain.operation("Fill", dryv.Operation(output=text))
    base = dryv.Field(text)
    configured_field = base.sources(fill=Source.value(operation.output))

    @domain.schema("Example")
    class Example(dryv.Schema):
        plain = base
        configured = configured_field

    state = next(
        item.state
        for item in dryv.App("fresh_fields").groups(domain).snapshot().declarations
        if item.name == "Example"
    )
    assert isinstance(state, SchemaState)
    assert state.fields["plain"].sources is None
    assert state.fields["configured"].sources is not None


def test_registered_calculations_and_structured_literals_can_supply_field_defaults() -> None:
    domain = dryv.Group("field_defaults")
    text = domain.property("Text", dryv.Property.string())
    default_label = domain.computation("Label", dryv.expression.value("Untitled"))

    @domain.schema("Profile")
    class Profile(dryv.Schema):
        name = dryv.Field(text)

    @domain.schema("Preferences")
    class Preferences(dryv.Schema):
        label = dryv.Field(text).default(default_label)
        profile = dryv.Field(Profile).default({"name": "Default"})
        profiles = dryv.Field(Profile).array().default([{"name": "First"}])

    state = next(
        item.state
        for item in dryv.App("field_defaults").groups(domain).snapshot().declarations
        if item.name == "Preferences"
    )
    assert isinstance(state, SchemaState)
    assert state.fields["label"].default == default_label.ref.ref()
    assert state.fields["profile"].default == {"name": "Default"}
    assert state.fields["profiles"].default == [{"name": "First"}]


def test_query_selection_is_independent_of_presence_access_and_persistence() -> None:
    domain = dryv.Group("selection")
    text = domain.property("Text", dryv.Property.string())

    @domain.schema("Example")
    class Example(dryv.Schema):
        default = dryv.Field(text).query(select=dryv.Selection.DEFAULT)
        optional = dryv.Field(text).query(select=dryv.Selection.OPTIONAL)
        never = dryv.Field(text).query(select=dryv.Selection.NEVER)

    state = next(
        item.state
        for item in dryv.App("selection").groups(domain).snapshot().declarations
        if item.name == "Example"
    )
    assert isinstance(state, SchemaState)
    assert state.facets is None
    for name in ("default", "optional", "never"):
        field = state.fields[name]
        assert field.query is not None and field.query.select == name
        assert field.optional is None
        assert field.policy is None and field.sensitive is None
