"""Independent limits keep their own key, and a shared limit is never dropped."""

from pathlib import Path

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_every_declared_limit_is_kept_with_its_key(tmp_path: Path) -> None:
    group = dryv.Group("identity")
    address = group.property("Email", dryv.Property.string())

    @group.schema("Draft")
    class Draft(dryv.Schema):
        email = dryv.Field(address)

    class Input(dryv.Input):
        draft = dryv.Field(Draft)

    sign_in = group.operation("SignIn", dryv.Operation(input=Input))
    sign_in.rate_limit(limit=10, window=900, key=sign_in.input.field(Input.draft).at(Draft.email))
    sign_in.rate_limit(limit=100, window=900, key=dryv.trusted("client_address"))

    ir = compile_ir(dryv.App("identity").groups(group).snapshot())

    assert [item.limit for item in ir.operations["identity.SignIn"].execution.rate_limits] == [
        10,
        100,
    ]
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "ratelimits"))
