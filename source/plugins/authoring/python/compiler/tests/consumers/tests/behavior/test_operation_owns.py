"""`owns` names the input field that owns records created before a signed-in actor exists."""

import pytest
from dryv.author import dryv
from dryv.author.contracts.diagnostics import AuthoringError
from dryv.author.operation import Operation
from dryv.compiler.modules.lowering import compile_ir
from dryv.compiler.modules.resolution.index import AuthoringValidationError


def _group(name: str) -> tuple[dryv.Group, type[dryv.Schema], type[dryv.Schema]]:
    group = dryv.Group(name)
    Id = group.property("Id", dryv.Property.string())

    class Actor(dryv.Context):
        account = dryv.slot(Id)

    SignedIn = group.policy("SignedIn", provides=Actor)

    @group.schema("Passkey", role=dryv.SchemaRole.ENTITY)
    class Passkey(dryv.Schema):
        id = dryv.Field(Id)
        account_id = dryv.Field(Id)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("passkeys").identity(cls.id),
                owner=dryv.Owner(cls.account_id, SignedIn.field(Actor.account)),
            )

    @group.schema("Register")
    class Register(dryv.Schema):
        id = dryv.Field(Id)
        account_id = dryv.Field(Id)

    return group, Passkey, Register


def test_a_create_before_sign_in_takes_its_owner_from_the_owns_input() -> None:
    group, Passkey, Register = _group("owns_ok")

    @group.operation
    class Finish(Operation):
        input = Register
        role = dryv.OperationRole.CREATE
        owns = (Register.account_id,)
        writes = dryv.Mutation.create(Passkey)

    ir = compile_ir(dryv.App("owns_ok").groups(group).snapshot())
    assert ir.operations["owns_ok.Finish"].owns == "account_id"


def test_without_owns_the_same_create_needs_a_scope() -> None:
    group, Passkey, Register = _group("owns_missing")

    @group.operation
    class Finish(Operation):
        input = Register
        writes = dryv.Mutation.create(Passkey)

    with pytest.raises(AuthoringValidationError, match="owner"):
        compile_ir(dryv.App("owns_missing").groups(group).snapshot())


def test_owns_names_an_input_field_of_the_operation() -> None:
    group, Passkey, Register = _group("owns_bad")

    with pytest.raises((AuthoringError, AuthoringValidationError, RuntimeError)):

        @group.operation
        class Finish(Operation):
            input = Register
            owns = (Passkey.account_id,)
            writes = dryv.Mutation.create(Passkey)

        compile_ir(dryv.App("owns_bad").groups(group).snapshot())


def test_a_handwritten_operation_scopes_an_owned_record_without_a_write_role() -> None:
    group = dryv.Group("owns_scope")
    Id = group.property("Id", dryv.Property.string())

    class Actor(dryv.Context):
        account = dryv.slot(Id)

    SignedIn = group.policy("SignedIn", provides=Actor)

    @group.schema("Passkey", role=dryv.SchemaRole.ENTITY)
    class Passkey(dryv.Schema):
        id = dryv.Field(Id)
        account_id = dryv.Field(Id)

        @classmethod
        def facets(cls) -> dryv.SchemaFacets:
            return dryv.SchemaFacets(
                storage=dryv.Storage("passkeys").identity(cls.id),
                owner=dryv.Owner(cls.account_id, SignedIn.field(Actor.account)),
            )

    @group.operation
    class Show(Operation):
        output = Passkey
        policies = (SignedIn,)
        scope = (Passkey.account_id, SignedIn, Actor.account)
        custom = ("external",)

    ir = compile_ir(dryv.App("owns_scope").groups(group).snapshot())
    assert ir.operations["owns_scope.Show"].scope is not None


def test_a_handwritten_sign_in_names_the_output_field_that_carries_the_owner() -> None:
    group, Passkey, _ = _group("owns_out")

    @group.operation
    class SignIn(Operation):
        output = Passkey
        owns = (Passkey.account_id,)
        custom = ("external",)

    ir = compile_ir(dryv.App("owns_out").groups(group).snapshot())
    operation = ir.operations["owns_out.SignIn"]
    assert operation.owns_output == "account_id" and operation.owns is None
