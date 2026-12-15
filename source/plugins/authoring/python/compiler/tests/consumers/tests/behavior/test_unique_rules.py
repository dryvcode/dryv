"""A unique rule keeps its fields and the failure a caller sees."""

from pathlib import Path

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_a_unique_rule_names_its_failure(tmp_path: Path) -> None:
    group = dryv.Group("teams")
    address = group.property("Email", dryv.Property.string())
    invited = group.failure("AlreadyInvited", "ALREADY_INVITED")

    @group.schema("Invitation")
    class Invitation(dryv.Schema):
        email = dryv.Field(address)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(unique=(dryv.Unique(cls.email, failure=invited),))

    ir = compile_ir(dryv.App("teams").groups(group).snapshot())

    (rule,) = ir.schemas["teams.Invitation"].unique or []
    assert rule.fields == ["email"] and rule.failure.ref == "#/failures/teams.AlreadyInvited"
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "uniquerules"))
