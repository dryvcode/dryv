"""Named structured values preserve field contracts across symbolic path consumers."""

import sys
from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.author.contracts import ContextExpressionState
from dryv.author.modules.persistence.transaction import Transaction
from dryv.author.modules.persistence.transaction_values import Scope
from dryv.author.modules.persistence.transactions import TransactionBuilder


def test_nested_composite_paths_are_available_in_transactions_expressions_and_workflows() -> None:
    domain = dryv.Group("structured")
    Text = domain.property("Text", dryv.Property.string())

    class Address(dryv.Composite):
        city = dryv.Field(Text)

    AddressValue = domain.property(
        "Address", dryv.Property.composite(Address).description("A city")
    )

    @domain.schema("Request")
    class Request(dryv.Schema):
        address = dryv.Field(AddressValue)

    tx = Transaction(TransactionBuilder(), Request, Scope())
    city = tx.input.field(Request.address).field(Address.city)
    assert city.scope is tx.scope

    class RequestContext(dryv.Context):
        request = dryv.slot(Request)
        address = dryv.slot(AddressValue)

    context = dryv.Environment(RequestContext)
    expression = context.field(RequestContext.request).field(Request.address).field(Address.city)
    node = expression.raw.node()
    assert isinstance(node, ContextExpressionState)
    assert node.path == ("address", "city")
    address = context.field(RequestContext.address).field(Address.city).raw.node()
    assert isinstance(address, ContextExpressionState)
    assert address.path == ("city",)

    class Inputs(dryv.Ports):
        request = dryv.Port(Request)

    flow = dryv.Workflow(inputs=Inputs)
    flow.input(Inputs.request).field(Request.address).field(Address.city)


def test_structured_consumer_compiles_through_actual_subprocess() -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    entry = Path(__file__).resolve().parents[2] / "structured_author.py"
    captured = capture_author_entrypoint(str(entry), python_executable=sys.executable)
    assert validate_runtime_ir(compile_ir(captured.state)).valid


def test_named_structured_paths_have_independent_typescript_semantics(tmp_path: Path) -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.serialization import semantic_ir_digest

    from capability_examples.structured import app
    from tests.support.compilation import typescript_example

    actual = compile_ir(app.snapshot())
    assert set(actual.schemas) == {"structured.Account", "structured.Request", "structured.Result"}
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(app.snapshot()))
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "structured")
    )


def test_optional_structured_paths_are_rejected_before_lowering() -> None:
    from capability_examples.structured import Address, AddressValue

    domain = dryv.Group("optional_structure")

    @domain.schema("Request")
    class Request(dryv.Schema):
        address = dryv.Field(AddressValue).optional()

    class Context(dryv.Context):
        request = dryv.slot(Request)

    class Inputs(dryv.Ports):
        request = dryv.Port(Request)

    tx = Transaction(TransactionBuilder(), Request, Scope())
    context = dryv.Environment(Context)
    flow = dryv.Workflow(inputs=Inputs)
    with pytest.raises(dryv.AuthoringError, match="present named object"):
        tx.input.field(Request.address).field(Address.city)
    with pytest.raises(dryv.AuthoringError, match="present named object"):
        context.field(Context.request).field(Request.address).field(Address.city)
    with pytest.raises(dryv.AuthoringError, match="present named object"):
        flow.input(Inputs.request).field(Request.address).field(Address.city)


def test_named_structured_paths_reject_foreign_member_owners_and_expired_scope() -> None:
    from capability_examples.structured import Account, AddressValue, Country, Request, Text

    class Foreign(dryv.Composite):
        country = dryv.Field(AddressValue)
        code = dryv.Field(Text)

    class Context(dryv.Context):
        request = dryv.slot(Request)

    class Inputs(dryv.Ports):
        request = dryv.Port(Request)

    tx = Transaction(TransactionBuilder(), Request, Scope())
    address = tx.input.field(Request.account).field(Account.address)
    with pytest.raises(dryv.AuthoringError, match="different schema"):
        address.field(Foreign.country)
    expr = (
        dryv.Environment(Context)
        .field(Context.request)
        .field(Request.account)
        .field(Account.address)
    )
    with pytest.raises(dryv.AuthoringError, match="different value declaration"):
        expr.field(Foreign.country)
    flow = dryv.Workflow(inputs=Inputs)
    value = flow.input(Inputs.request).field(Request.account).field(Account.address)
    with pytest.raises(dryv.AuthoringError, match="another schema"):
        value.field(Foreign.country)
    tx.scope.active = False
    with pytest.raises(dryv.AuthoringError, match="escaped"):
        address.field(Country.code)


def test_property_and_field_modifiers_preserve_named_composite_paths() -> None:
    domain = dryv.Group("shape_modifiers")
    Text = domain.property("Text", dryv.Property.string())

    class Address(dryv.Composite):
        city = dryv.Field(Text)

    base = dryv.Property.composite(Address)
    variants = (
        base.description("A city"),
        base.tags("location"),
        base.explain(dryv.Explanation.Kind.HINT, "Use a city name"),
        base.deprecated(since="0.1.0", reason="Example"),
        base.removed(since="0.1.0", reason="Example"),
    )
    for index, spec in enumerate(variants):
        AddressValue = domain.property(f"Address{index}", spec)

        @domain.schema(f"Request{index}")
        class Request(dryv.Schema):
            address = dryv.Field(AddressValue).description("Location").tags("profile")

        tx = Transaction(TransactionBuilder(), Request, Scope())
        assert tx.input.field(Request.address).field(Address.city).scope is tx.scope


@pytest.mark.parametrize("usage", ["optional", "nullable"])
def test_engine_rejects_binding_paths_through_absent_composites(usage: str) -> None:
    from dryv.compiler.modules.lowering import compile_ir
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    from capability_examples.structured import app

    ir = compile_ir(app.snapshot())
    address = ir.properties.composites["structured.Address"]
    address.fields["country"] = address.fields["country"].model_copy(update={usage: True})
    result = validate_runtime_ir(ir)
    assert not result.valid
    assert {
        diagnostic.code
        for diagnostic in result.diagnostics
        if diagnostic.message == "binding paths cannot dereference optional or nullable values"
    } >= {"ir.query.invalid", "ir.workflow.source_path_invalid"}
