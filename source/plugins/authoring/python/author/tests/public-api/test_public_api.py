from dryv.author import dryv
from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.property import Property
from dryv.author.schema import Field, Schema


def test_serialized_http_state_is_not_a_public_constructor_input() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    from dryv.author.contracts import RepresentationState
    from dryv.author.http import Representation

    construct = cast(Callable[[RepresentationState], object], Representation)
    with pytest.raises(TypeError):
        construct(RepresentationState(kind="json"))


def test_application_group_creation_returns_the_typed_public_group() -> None:
    app = App("typed")
    domain = app.group("domain")
    assert isinstance(domain, Group)
    title = domain.property("Title", Property.string())

    @domain.schema("Message")
    class Message(Schema):
        text = Field(title)

    assert {item.name for item in app.snapshot().declarations} == {"Title", "Message"}


def test_domain_imports_and_facade_share_the_same_definitions() -> None:
    assert Field is dryv.Field
    assert Schema is dryv.Schema
    assert App is dryv.App
    assert Group is dryv.Group
    assert Property is dryv.Property


def test_field_array_cardinality_is_preserved_without_changing_element_types() -> None:
    from dryv.author.contracts import FieldArrayState, SchemaState

    group = Group("batches")
    title = group.property("Title", Property.string())

    @group.schema("Batch")
    class Batch(Schema):
        titles = Field(title).array(min=1, max=5)
        pair = Field(title).array(2)

    snapshot = App("batches").groups(group).snapshot()
    state = next(item.state for item in snapshot.declarations if item.name == "Batch")
    assert isinstance(state, SchemaState)
    assert state.fields["titles"].array == FieldArrayState(min=1, max=5)
    assert state.fields["pair"].array == FieldArrayState(min=2, max=2)


def test_field_metadata_modifiers_leave_the_original_declaration_unchanged() -> None:
    from dryv.author import Explanation
    from dryv.author.contracts import SchemaState

    domain = Group("fieldcopy")
    title = domain.property("Title", Property.string())
    original = Field(title)
    annotated = original.explain(Explanation.Kind.HINT, "A useful title")

    @domain.schema("Plain")
    class Plain(Schema):
        title = original

    @domain.schema("Annotated")
    class Annotated(Schema):
        title = annotated

    states = {
        item.name: item.state
        for item in App("fieldcopy").groups(domain).snapshot().declarations
        if isinstance(item.state, SchemaState)
    }
    assert isinstance(states["Plain"], SchemaState)
    assert isinstance(states["Annotated"], SchemaState)
    assert states["Plain"].fields["title"].explanations is None
    assert states["Annotated"].fields["title"].explanations is not None
    assert len(states["Annotated"].fields["title"].explanations) == 1


def test_registered_handles_cannot_be_built_from_internal_references() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    group = Group("handles")
    Title = group.property("Title", Property.string())

    class Context(dryv.Context):
        title = dryv.slot(Title)

    cases: tuple[tuple[object, tuple[object, ...]], ...] = (
        (dryv.Failure, (Title.ref,)),
        (dryv.Policy, (Title.ref, Context)),
        (dryv.Expression, (Title.ref, Context)),
        (dryv.ReadHandle, (Title.ref,)),
        (dryv.TransactionHandle, (Title.ref,)),
        (dryv.Computation, (Title.ref, Context, Title)),
        (dryv.ObjectComputation, (Title.ref, Context, Schema)),
    )
    for handle, values in cases:
        constructor = cast(Callable[..., object], handle)
        with pytest.raises(TypeError):
            constructor(*values)


def test_directional_ports_cannot_be_constructed_from_serialized_references() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    group = Group("ports")
    Title = group.property("Title", Property.string())

    @group.schema("Payload")
    class Payload(Schema):
        title = Field(Title)

    operation = dryv.Operation(input=Payload, output=Payload)
    values: tuple[tuple[object, tuple[object, ...]], ...] = (
        (dryv.InputPort, (Payload, operation.input.ref)),
        (dryv.InputField, (operation.input.ref, Payload.title)),
        (dryv.OutputPort, (Payload, operation.output.ref)),
        (dryv.ValueOutput, (Title, operation.output.ref)),
        (dryv.ArrayOutput, (Title, operation.output.ref)),
    )
    for handle, args in values:
        constructor = cast(Callable[..., object], handle)
        with pytest.raises(TypeError):
            constructor(*args)


def test_transaction_values_and_bindings_cannot_be_forged_from_raw_state() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    from dryv.author.modules.persistence.transaction import Transaction
    from dryv.author.modules.persistence.transaction_values import Scope
    from dryv.author.modules.persistence.transactions import TransactionBuilder

    domain = Group("symbolic_handles")
    Text = domain.property("Text", Property.string())

    @domain.schema("Payload")
    class Payload(Schema):
        text = Field(Text)

    class Context(dryv.Context):
        value = dryv.slot(Text)

    tx = Transaction(TransactionBuilder(), Payload, Scope())
    value = tx.input.field(Payload.text)
    cases: tuple[tuple[object, tuple[object, ...]], ...] = (
        (dryv.Value, (value.raw, value.scope)),
        (dryv.ObjectValue, (Payload, tx.input.raw, tx.scope)),
        (dryv.FieldBinding, (Payload.text, value)),
        (dryv.ContextBinding, (Context.value, value)),
        (dryv.Result, (Payload, (dryv.bind(Payload.text, value),))),
    )
    for handle, args in cases:
        constructor = cast(Callable[..., object], handle)
        with pytest.raises(TypeError):
            constructor(*args)


def test_workflow_values_cannot_be_forged_from_lowering_callbacks() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    def invalid_source(context: object) -> None:
        return None

    constructor = cast(Callable[..., object], dryv.FlowValue)
    with pytest.raises(TypeError):
        constructor(invalid_source)


def test_structured_handles_preserve_the_scalar_contract_without_advertising_scalar_fields() -> (
    None
):
    from dryv.author.modules.persistence.transaction import Transaction
    from dryv.author.modules.persistence.transaction_values import Scope
    from dryv.author.modules.persistence.transactions import TransactionBuilder

    domain = Group("structured_handles")
    Text = domain.property("Text", Property.string())

    class Address(dryv.Composite):
        city = Field(Text)

    AddressValue = domain.property("Address", Property.composite(Address))

    @domain.schema("Payload")
    class Payload(Schema):
        address = Field(AddressValue)
        label = Field(Text)

    class Context(dryv.Context):
        request = dryv.slot(Payload)

    tx = Transaction(TransactionBuilder(), Payload, Scope())
    address = tx.input.field(Payload.address)
    assert isinstance(address, dryv.ObjectValue)
    assert isinstance(address, dryv.Value)
    assert not hasattr(tx.input.field(Payload.label), "field")
    context = dryv.Environment(Context).field(Context.request)
    assert isinstance(context, dryv.Expr)
    assert isinstance(context.field(Payload.address), dryv.ObjectExpr)
    assert not hasattr(context.field(Payload.label), "field")


def test_expression_constructors_cannot_erase_context_ownership_metadata() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    raw = dryv.expression.value(True).raw
    constructor = cast(Callable[..., object], dryv.Expr)
    with pytest.raises(TypeError):
        constructor(raw)


def test_canonical_literal_conversion_rejects_non_finite_numbers_recursively() -> None:
    import math

    import pytest

    from dryv.author.modules.foundation.values import canonical_literal

    for value in (math.nan, math.inf, -math.inf, [math.inf], {"value": math.nan}):
        with pytest.raises(dryv.AuthoringError, match="finite"):
            canonical_literal(value)


def test_query_symbols_cannot_be_forged_from_raw_state_and_callback_scopes() -> None:
    from collections.abc import Callable
    from typing import cast

    import pytest

    from dryv.author.contracts import QueryColumnState, QueryNullState, QueryOrderState
    from dryv.author.modules.persistence.queries import QueryColumn
    from dryv.author.modules.persistence.query import QueryScope

    domain = Group("query_handles")
    Text = domain.property("Text", Property.string())

    @domain.schema("Item")
    class Item(Schema):
        title = Field(Text)

    class Search(dryv.Parameters):
        title = dryv.Parameter(Text)

    scope = QueryScope(Search)
    column = QueryColumnState((), Item.title.reference())
    cases: tuple[tuple[object, tuple[object, ...]], ...] = (
        (dryv.Argument, (Search.title, scope)),
        (dryv.QueryValue, (QueryColumn(column), scope)),
        (dryv.Predicate, (QueryNullState(column, False), scope)),
        (dryv.Order, (QueryOrderState(column, "asc"), scope)),
    )
    for handle, args in cases:
        constructor = cast(Callable[..., object], handle)
        with pytest.raises(TypeError):
            constructor(*args)
