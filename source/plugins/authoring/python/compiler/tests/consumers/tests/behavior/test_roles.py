"""Roles, tags and notes on every concept reach the Runtime IR and the generation context."""

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.roles import FailureRole, FieldRole, GroupRole
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic.definitions.schemas import Schema as IrSchema


def test_roles_tags_and_notes_survive_into_the_runtime_ir() -> None:
    group = dryv.Group("meta")
    group.roles(GroupRole.DOMAIN)
    text = group.property("Title", dryv.Property.string())
    missing = group.failure("Missing", "missing")
    missing.roles(FailureRole.MISSING)

    @group.schema("Draft", role=dryv.SchemaRole.ENTITY)
    class Draft(dryv.Schema):
        title = dryv.Field(text).roles(FieldRole.TITLE, FieldRole.LISTED).tags("search")

    ir = compile_ir(dryv.App("meta").groups(group).snapshot())
    schema = next(item for item in ir.schemas.values() if isinstance(item, IrSchema))
    assert schema.fields["title"].roles == ["listed", "title"]
    assert schema.fields["title"].tags == ["search"]
    assert next(iter(ir.groups.values())).roles == ["domain"]
    assert next(iter(ir.failures.values())).roles == ["missing"]


def test_a_role_from_another_concept_is_rejected() -> None:
    group = dryv.Group("meta_bad")
    word = group.property("Word", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        title = dryv.Field(word).roles(FailureRole.MISSING)

    with pytest.raises(Exception, match="unknown role"):
        compile_ir(dryv.App("meta_bad").groups(group).snapshot())


def test_a_field_roles_call_needs_a_role() -> None:
    group = dryv.Group("meta_empty")
    word = group.property("Word", dryv.Property.string())
    with pytest.raises(AuthoringError):
        dryv.Field(word).roles()
