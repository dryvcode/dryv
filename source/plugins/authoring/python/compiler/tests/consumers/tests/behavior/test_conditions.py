"""`@condition` names a fact about a record; `Unique(when=)` uses it."""

from typing import Any

import pytest
from dryv.author import dryv
from dryv.author.condition import EMPTY, NOW, condition
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def _group() -> tuple[dryv.Group, Any, Any, Any, Any]:
    g = dryv.Group("cond")
    Id = g.property("Id", dryv.Property.string())
    Instant = g.property("Instant", dryv.Property.temporal.instant().precision("millisecond"))
    taken = g.failure("Taken", "TAKEN")
    return g, Id, Instant, taken, g.property("Text", dryv.Property.string())


def test_a_condition_is_an_expression_a_unique_rule_can_name() -> None:
    g, Id, Instant, taken, Text = _group()

    @g.schema("Invite")
    class Invite(dryv.Schema):
        id = dryv.Field(Id).system()
        email = dryv.Field(Text)
        accepted_at = dryv.Field(Instant).maybe()

        @condition
        def pending(cls: Any) -> Any:
            """Not answered yet."""
            return cls.accepted_at == EMPTY

        @classmethod
        def rules(cls) -> tuple[dryv.Unique, ...]:
            return (dryv.Unique(cls.email, when=cls.pending, failure=taken),)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("invites").identity(cls.id))

    ir = compile_ir(dryv.App("cond").groups(g).snapshot())
    assert "cond.InvitePending" in ir.expressions
    assert ir.schemas["cond.Invite"].unique[0].when.ref == "#/expressions/cond.InvitePending"  # type: ignore[index, union-attr]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []


def test_conditions_combine_with_and_or_not_and_now() -> None:
    g, Id, Instant, _, Text = _group()

    @g.schema("Invite")
    class Invite(dryv.Schema):
        id = dryv.Field(Id).system()
        accepted_at = dryv.Field(Instant).maybe()
        expires_at = dryv.Field(Instant)
        state = dryv.Field(Text)

        @condition
        def open(cls: Any) -> Any:
            return (cls.accepted_at == EMPTY) & (cls.expires_at > NOW) & ~(cls.state == "void")

    ir = compile_ir(dryv.App("cond").groups(g).snapshot())
    assert "cond.InviteOpen" in ir.expressions


def test_a_condition_names_a_field_the_record_has() -> None:
    g, Id, _, _, _ = _group()
    with pytest.raises(AuthoringError, match="no field"):

        @g.schema("Invite")
        class Invite(dryv.Schema):
            id = dryv.Field(Id).system()

            @condition
            def broken(cls: Any) -> Any:
                return cls.missing == EMPTY
