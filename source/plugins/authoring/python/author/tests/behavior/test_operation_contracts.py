"""Operation references do not depend on matching input/output contracts."""

import pytest

from dryv.author import dryv
from dryv.author.contracts import OperationState


def test_cache_invalidation_targets_keep_their_distinct_port_shapes() -> None:
    group = dryv.Group("operation_invalidation")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Request")
    class Request(dryv.Schema):
        name = dryv.Field(text)

    update = group.operation("Update", dryv.Operation(input=Request))
    single = group.operation("Single", dryv.Operation(output=text))
    many = group.operation("Many", dryv.Operation(output=Request, array=True))
    update.invalidates(single, many)
    state = next(
        item.state
        for item in dryv.App("invalidation").groups(group).snapshot().declarations
        if item.name == "Update"
    )
    assert isinstance(state, OperationState) and state.execution is not None
    assert len(state.execution.invalidates) == 2
    assert state.effects is None
    with pytest.raises(dryv.AuthoringError, match="registered"):
        update.invalidates(dryv.Operation())


def test_default_assignments_cannot_silently_change_the_selected_field() -> None:
    group = dryv.Group("default_assignment_owner")
    text = group.property("Text", dryv.Property.string())

    @group.schema("Record")
    class Record(dryv.Schema):
        first = dryv.Field(text).default("first")
        second = dryv.Field(text).default("second")

    with pytest.raises(dryv.AuthoringError, match="target field"):
        dryv.assign(Record.second, dryv.default_assignment(Record.first))


def test_inline_inputs_inherit_fields_and_keep_optionality() -> None:
    group = dryv.Group("inline_inheritance")
    text = group.property("Text", dryv.Property.string())

    class Root(dryv.Input):
        root = dryv.Field(text)

    class Query(Root):
        cursor = dryv.Field(text).optional()

    operation = dryv.Operation(input=Query)
    group.operation("Read", operation)
    assert operation.input.field(Query.root).port.index == 0
    assert operation.input.field(Query.cursor).port.index == 1
    state = next(
        item.state
        for item in dryv.App("inline").groups(group).snapshot().declarations
        if item.name == "Read"
    )
    assert isinstance(state, OperationState)
    assert [(port.name, port.optional) for port in state.inputs] == [
        ("root", None),
        ("cursor", True),
    ]

    class Listed(dryv.Input):
        values = dryv.Field(text).array()

    dryv.Operation(input=Listed)

    class Hidden(dryv.Input):
        values = dryv.Field(text).cursor()

    with pytest.raises(dryv.AuthoringError, match="'values'"):
        dryv.Operation(input=Hidden)


def test_a_decorated_property_is_a_record_key() -> None:
    group = dryv.Group("decorated_record_key")

    @group.property("Identifier")
    class Identifier(dryv.Property[str]):
        base = dryv.Property.string()

    text = group.property("Text", dryv.Property.string())
    assert dryv.Property.record(Identifier, text) is not None
