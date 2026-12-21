from __future__ import annotations

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir


def test_a_schema_marks_an_inherited_field_as_its_deletion_marker() -> None:
    group = dryv.Group("records")
    identity = group.property("Id", dryv.Property.string.uuid())
    instant = group.property("At", dryv.Property.temporal.instant().precision("millisecond"))

    @group.schema("Base")
    class Base(dryv.Schema):
        id = dryv.Field(identity)
        deleted_at = dryv.Field(instant).nullable()

    @group.schema("Org")
    class Org(Base):
        soft_delete = Base.deleted_at

    ir = compile_ir(dryv.App("records").groups(group).snapshot())
    assert ir.schemas["records.Org"].soft_delete == "deleted_at"


def test_a_slot_of_a_property_class_is_a_scalar() -> None:
    group = dryv.Group("slots")

    @group.property("Uuid")
    class Uuid(dryv.Property[str]):
        base = dryv.Property.string.uuid()

    plain = group.property("Plain", dryv.Property.string.uuid())
    assert type(dryv.slot(Uuid)) is type(dryv.slot(plain))
