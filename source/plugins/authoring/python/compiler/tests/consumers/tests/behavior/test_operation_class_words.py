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


def test_a_class_read_binds_a_parameter_to_a_policy_value_and_names_the_missing_failure() -> None:
    group = dryv.Group("bound")
    Id = group.property("Id", dryv.Property.string())

    class Actor(dryv.Context):
        account = dryv.slot(Id)

    SignedIn = group.policy("SignedIn", provides=Actor)
    NotFound = group.failure("NotFound", "NOT_FOUND")

    @group.schema("Account", role=dryv.SchemaRole.ENTITY)
    class Account(dryv.Schema):
        id = dryv.Field(Id)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(storage=dryv.Storage("accounts").identity(cls.id))

    class ById(dryv.Parameters):
        id = dryv.Parameter(Id)

    read = group.read(
        "ById",
        dryv.Read(Account)
        .params(ById)
        .select(Account.id)
        .where(lambda row, args: (row.field(Account.id).equal(args.field(ById.id)),))
        .zero_or_one(),
    )

    @group.schema("AccountRow", query=read)
    class AccountRow(dryv.Schema):
        pass

    @group.operation
    class GetAccount(Operation):
        output = AccountRow
        policies = (SignedIn,)
        failures = (NotFound,)
        reads = read
        binds = (ById.id, SignedIn, Actor.account)
        missing = NotFound

    ir = compile_ir(dryv.App("bound").groups(group).snapshot())
    query = ir.operations["bound.GetAccount"].query
    assert query is not None and query.missing is not None
    assert "id" in query.parameters


def test_custom_declares_a_handwritten_body_with_its_effects() -> None:
    group = dryv.Group("handwritten")
    Id = group.property("Id", dryv.Property.string())

    @group.schema("Key")
    class Key(dryv.Schema):
        id = dryv.Field(Id)

    @group.operation
    class Sync(Operation):
        input = Key
        custom = ("external",)

    ir = compile_ir(dryv.App("handwritten").groups(group).snapshot())
    effects = ir.operations["handwritten.Sync"].effects
    assert effects is not None and effects.external is True
