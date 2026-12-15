"""Data steps carry the ownership an ordinary operation on their record would."""

from pathlib import Path

from dryv.author import dryv
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.serialization import semantic_ir_digest
from dryv.engine.modules.semantic.validation import validate_runtime_ir

from tests.support.compilation import typescript_example


def _teams() -> DryvIR:
    g = dryv.Group("teams")
    identifier = g.property("Id", dryv.Property.string.uuid())

    class Actor(dryv.Context):
        tenant = dryv.slot(identifier)

    member = g.policy("Member", provides=Actor)
    missing = g.failure("Missing", "MISSING")

    class Database(dryv.Stores):
        main = dryv.Store("main")

    @g.schema("Invitation", role=dryv.SchemaRole.ENTITY)
    class Invitation(dryv.Schema):
        id = dryv.Field(identifier)
        tenant = dryv.Field(identifier)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("invitations", store=Database.main).primary_key(cls.id),
                owner=dryv.Owner(cls.tenant, member.field(Actor.tenant)),
            )

    @g.schema("Membership", role=dryv.SchemaRole.ENTITY)
    class Membership(dryv.Schema):
        id = dryv.Field(identifier)
        tenant = dryv.Field(identifier)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("memberships", store=Database.main).primary_key(cls.id),
                owner=dryv.Owner(cls.tenant, member.field(Actor.tenant)),
            )

    @g.schema("Request")
    class Request(dryv.Schema):
        id = dryv.Field(identifier)

    @g.schema("Answer")
    class Answer(dryv.Schema):
        id = dryv.Field(identifier)
        tenant = dryv.Field(identifier)

    joined = g.event("Joined", dryv.Event(payload=Answer).delivery(dryv.GUARANTEED))

    def steps(tx: dryv.Transaction[Request]) -> dryv.Result[Answer]:
        invite = tx.get(
            "invite",
            Invitation,
            dryv.bind(Invitation.id, tx.input.field(Request.id)),
            missing=missing,
        )
        added = tx.create(
            "member", Membership, dryv.bind(Membership.id, invite.field(Invitation.id))
        )
        tx.delete(
            "used",
            Invitation,
            dryv.bind(Invitation.id, invite.field(Invitation.id)),
            missing=missing,
        )
        answer = (
            dryv.bind(Answer.id, added.field(Membership.id)),
            dryv.bind(Answer.tenant, added.field(Membership.tenant)),
        )
        tx.emit("announce", joined, *answer)
        return dryv.result(Answer, *answer)

    accept = g.transaction("Accept", input=Request, output=Answer, steps=steps)
    g.operation(
        "Run",
        dryv.Operation(input=Request, output=Answer).query(accept).failures(missing).emits(joined),
    )
    return compile_ir(dryv.App("teams").groups(g).stores(Database).snapshot())


def test_data_steps_are_scoped_and_match_typescript(tmp_path: Path) -> None:
    ir = _teams()
    assert validate_runtime_ir(ir).valid
    assert semantic_ir_digest(ir) == semantic_ir_digest(typescript_example(tmp_path, "datasteps"))
    plan = persistence_plan(ir, "teams.Run", ir.operations["teams.Run"])
    assert plan.atomic is not None
    invite, member, used, _ = plan.atomic.steps
    assert invite.operation is not None and invite.operation.scope[0].field == "tenant"
    assert member.operation is not None and member.operation.write is not None
    assert "tenant" in {item.field for item in member.operation.write.set}
    assert used.operation is not None and used.operation.scope


def test_a_data_step_without_its_owner_scope_is_refused() -> None:
    ir = _teams().model_copy(deep=True)
    query = ir.queries["teams.Accept"]
    assert isinstance(query, TransactionQuery)
    query.steps[0] = query.steps[0].model_copy(update={"scope": None})
    result = validate_runtime_ir(ir)
    assert "ir.operation.owner_scope_missing" in {item.code for item in result.diagnostics}
