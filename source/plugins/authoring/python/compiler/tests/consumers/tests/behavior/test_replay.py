"""A field called client and an independently supplied client key remain distinct."""

from pathlib import Path

import pytest
from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_replay_boundaries_and_nested_keys(tmp_path: Path) -> None:
    group = dryv.Group("orders")
    identifier = group.property("Id", dryv.Property.string.uuid())

    class Actor(dryv.Context):
        tenant = dryv.slot(identifier)

    member = group.policy("Member", provides=Actor)

    @group.schema("Draft")
    class Draft(dryv.Schema):
        reference = dryv.Field(identifier)

    class Input(dryv.Input):
        draft = dryv.Field(Draft)

    submit = group.operation("Submit", dryv.Operation(input=Input).requires(member))
    submit.confirm(submit.input.field(Input.draft).at(Draft.reference))
    submit.idempotent_by(
        submit.input.field(Input.draft).at(Draft.reference),
        boundary=member.field(Actor.tenant),
        retention=3600,
    )
    group.operation(
        "Refresh", dryv.Operation().idempotent_by("client", boundary="caller", retention=60)
    )
    ir = compile_ir(dryv.App("orders").groups(group).snapshot())
    replay = ir.operations["orders.Submit"].execution.idempotency
    assert replay is not None and replay.key != "client"
    assert replay.key.path == ["reference"]
    assert ir.operations["orders.Submit"].execution.approval == [replay.key]
    assert replay.boundary != "caller" and replay.boundary.name == "tenant"
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "replay"))


def test_empty_replay_window_is_refused_at_the_declaration() -> None:
    with pytest.raises(dryv.AuthoringError, match="replay retention"):
        dryv.Operation().idempotent_by("client", boundary="caller", retention=0)


def test_confirmation_rejects_an_empty_or_foreign_selection() -> None:
    group = dryv.Group("orders")
    reference = group.property("Reference", dryv.Property.string.uuid())

    class Input(dryv.Input):
        order = dryv.Field(reference)

    create = group.operation("Create", dryv.Operation(input=Input))
    cancel = group.operation("Cancel", dryv.Operation(input=Input))
    with pytest.raises(dryv.AuthoringError, match="at least one input"):
        create.confirm()
    with pytest.raises(dryv.AuthoringError, match="own inputs"):
        cancel.confirm(create.input.field(Input.order))
