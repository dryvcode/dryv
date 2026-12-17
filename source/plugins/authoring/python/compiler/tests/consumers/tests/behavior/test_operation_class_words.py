"""A class operation states role, scope, limit, once, retry, confirm and writes as words."""

from dryv.author import dryv
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.validation import validate_runtime_ir


def test_a_class_operation_writes_its_behavior_as_words() -> None:
    group = dryv.Group("words")
    Id = group.property("Id", dryv.Property.string())

    class Actor(dryv.Context):
        account = dryv.slot(Id)

    SignedIn = group.policy("SignedIn", provides=Actor)

    @group.schema("Item", role=dryv.SchemaRole.ENTITY)
    class Item(dryv.Schema):
        id = dryv.Field(Id)
        account_id = dryv.Field(Id)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("items").identity(cls.id))

    @group.schema("Change")
    class Change(dryv.Schema):
        id = dryv.Field(Id)
        account_id = dryv.Field(Id)

    @group.operation
    class Update(Operation):
        input = Change
        policies = (SignedIn,)
        role = dryv.OperationRole.CREATE
        scope = (Item.account_id, SignedIn, Actor.account)
        limit = (10, 900, dryv.trusted("client_address"))
        once = True
        retry = (3, 2)
        confirm = (Change.id,)
        writes = dryv.Mutation.create(Item)

    ir = compile_ir(dryv.App("words").groups(group).snapshot())
    operation = ir.operations["words.Update"]
    assert operation.role == "create"
    assert operation.scope is not None
    assert operation.execution is not None
    assert operation.execution.idempotency is not None
    assert operation.execution.approval is not None
    assert operation.mutation is not None
    assert sorted(item.field.field for item in operation.mutation.set) == ["account_id", "id"]
    assert [item.code for item in validate_runtime_ir(ir).diagnostics] == []
