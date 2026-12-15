"""The deletion marker is declared on the schema and inherited from there."""

from pathlib import Path

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_a_schema_declares_its_deletion_marker(tmp_path: Path) -> None:
    group = dryv.Group("teams")
    removed = group.property("Removed", dryv.Property.temporal.instant().precision("microsecond"))

    @group.schema("Membership")
    class Membership(dryv.Schema):
        deletedAt = dryv.Field(removed).nullable()

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(soft_delete=cls.deletedAt)

    ir = compile_ir(dryv.App("teams").groups(group).snapshot())

    assert ir.schemas["teams.Membership"].soft_delete == "deletedAt"
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "softdelete"))
