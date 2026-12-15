"""Production author surfaces must agree on policy groups, field sources and sensitivity."""

from pathlib import Path

from dryv.author import dryv, either
from dryv.author.schedule import Daily, Schedule
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


def test_access_groups_and_input_metadata(tmp_path: Path) -> None:
    g = dryv.Group("gate")
    text = g.property("Text", dryv.Property.string())
    flag = g.property("Flag", dryv.Property.boolean())

    @g.schema("Draft")
    class Draft(dryv.Schema):
        title = dryv.Field(text)
        code = dryv.Field(text)

    @g.schema("View")
    class View(dryv.Schema):
        label = dryv.Field.project(Draft.title)

    class Input(dryv.Input):
        draft = dryv.Field(Draft)
        token = dryv.Field(text).sensitive()

    check = g.operation("Check", dryv.Operation(output=flag).role(dryv.OperationRole.VALIDATE))
    admin = g.policy("Admin", custom=True)
    staff = g.policy("Staff", custom=True)
    allowed = g.policy("Allowed", decides=check, includes=(staff,))
    invalid = g.failure("Invalid", "INVALID")
    send = g.operation(
        "Send",
        dryv.Operation(input=Input).requires(staff, either(admin, allowed)).failures(invalid),
    )
    send.failure_field(invalid, send.input.field(Input.token))
    assert send.input.field(Input.draft).at(Draft.title).port.path == ("title",)
    ir = compile_ir(dryv.App("gates").groups(g).snapshot())
    assert ir.schemas["gate.Draft"].field_order == ["title", "code"]
    assert ir.schemas["gate.View"].fields["label"].copied_from is not None
    assert semantic_ir_digest(ir) == semantic_ir_digest(
        typescript_example(tmp_path, "accessgroups")
    )


def test_explicit_cross_owner_access(tmp_path: Path) -> None:
    g = dryv.Group("records")
    identifier = g.property("Id", dryv.Property.string.uuid())

    class Actor(dryv.Context):
        tenant = dryv.slot(identifier)

    member = g.policy("Member", provides=Actor)
    admin = g.policy("Admin", custom=True).role(dryv.PolicyRole.AUTHORIZATION)

    @g.schema("Record")
    class Record(dryv.Schema):
        tenant = dryv.Field(identifier)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(owner=dryv.Owner(cls.tenant, member.field(Actor.tenant)))

    inspect = g.operation("Inspect", dryv.Operation(output=Record).requires(admin).across(Record))
    inspect.facets(dryv.OperationFacets(schedule=Schedule(Daily(3, 0, "Africa/Nairobi"))))
    ir = compile_ir(dryv.App("records").groups(g).snapshot())
    facet = ir.operations["records.Inspect"].facets.schedule
    assert facet and facet.schedule.kind == "daily"
    assert facet.schedule.time_zone == "Africa/Nairobi"
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "crossowner"))


def test_sensitive_query_requires_deliberate_exposure() -> None:
    import pytest
    from dryv.author.http import query
    from dryv.compiler.modules.resolution.index import AuthoringValidationError

    for allow in (False, True):
        g = dryv.Group("address")
        text = g.property("Text", dryv.Property.string())

        class Input(dryv.Input):
            code = dryv.Field(text).sensitive()

        op = g.feature("Search").operation("Lookup", dryv.Operation(input=Input))
        http = dryv.http.get("/find").input(
            op.input.field(Input.code), query("code", exposed=allow)
        )
        op.facets(dryv.OperationFacets(http=http))
        state = dryv.App("address").groups(g).snapshot()
        if allow:
            compile_ir(state)
        else:
            with pytest.raises(AuthoringValidationError, match="sensitive"):
                compile_ir(state)
