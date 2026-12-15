from __future__ import annotations

from dryv.engine.contracts.semantic import (
    DryvIR,
    Expression,
    ExpressionRef,
    ExpressionValue,
    Group,
    GroupRef,
    Info,
    Operation,
    OperationRef,
    PolicyRef,
    PrimitivePropertyRef,
    Properties,
    Schema,
    SchemaField,
    SchemaRef,
    StringProperty,
)
from dryv.engine.contracts.semantic.behavior.operations import Policy, PolicyContext
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.ownership import TEST_GROUP, owner_groups


def _expr(value: object) -> ExpressionValue:
    return ExpressionValue.model_validate(value)


def _base(
    *, policies: dict[str, Policy], expressions: dict[str, Expression] | None = None
) -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="policies",
        info=Info(title="Policies", version="1"),
        groups={**owner_groups(), "shared": Group(), "users": Group(), "tenants": Group()},
        properties=Properties(
            primitives={"shared.Id": StringProperty(group=TEST_GROUP, kind="text")}
        ),
        schemas={
            "users.User": Schema(
                group=TEST_GROUP,
                fields={
                    "id": SchemaField(kind="property", ref="#/properties/primitives/shared.Id")
                },
            ),
            "tenants.Tenant": Schema(
                group=TEST_GROUP,
                fields={
                    "id": SchemaField(kind="property", ref="#/properties/primitives/shared.Id")
                },
            ),
            "tenants.Membership": Schema(group=TEST_GROUP),
        },
        expressions=expressions or {},
        policies=policies,
    )


def _codes(policies: dict[str, Policy]) -> set[str]:
    return {item.code for item in validate_runtime_ir(_base(policies=policies)).diagnostics}


def test_policy_that_decides_nothing_is_rejected() -> None:
    assert "ir.policy.empty" in _codes({"users.Authenticated": Policy(group=TEST_GROUP)})


def test_policy_is_decided_one_way() -> None:
    policy = Policy(
        group=TEST_GROUP,
        custom=True,
        rule=ExpressionRef(ref="#/expressions/shared.Always"),
    )
    assert "ir.policy.multiple_decisions" in _codes({"users.Admin": policy})


def test_policy_inclusion_cycle_is_rejected() -> None:
    policies = {
        "users.Admin": Policy(
            group=TEST_GROUP, custom=True, includes=[PolicyRef(ref="#/policies/users.Viewer")]
        ),
        "users.Viewer": Policy(
            group=TEST_GROUP, custom=True, includes=[PolicyRef(ref="#/policies/users.Admin")]
        ),
    }
    assert "ir.policy.inclusion_cycle" in _codes(policies)


def test_policy_deciding_operation_must_resolve() -> None:
    policy = Policy(group=TEST_GROUP, decides=OperationRef(ref="#/operations/users.Missing"))
    assert "ir.policy.unresolved_reference" in _codes({"users.Admin": policy})


def test_policy_deciding_operation_must_be_a_read_answering_a_boolean() -> None:
    ir = _base(
        policies={
            "users.Admin": Policy(
                group=TEST_GROUP, decides=OperationRef(ref="#/operations/users.Create")
            )
        }
    )
    ir.operations["users.Create"] = Operation(group=TEST_GROUP, role="create")
    codes = {item.code for item in validate_runtime_ir(ir).diagnostics}
    assert {"ir.policy.decider_not_read_only", "ir.policy.decider_output_invalid"} <= codes


def test_unqualified_policy_identity_is_invalid() -> None:
    result = validate_runtime_ir(_base(policies={"Authenticated": Policy(group=TEST_GROUP)}))
    assert any(item.code == "ir.policy.invalid_name" for item in result.diagnostics)


def test_policy_context_supports_requires_provides_and_property_values() -> None:
    policy = Policy(
        group=GroupRef(ref="#/groups/tenants"),
        context=PolicyContext(
            requires={
                "user": SchemaRef(ref="#/schemas/users.User"),
                "tenantId": PrimitivePropertyRef(ref="#/properties/primitives/shared.Id"),
            },
            provides={
                "tenant": SchemaRef(ref="#/schemas/tenants.Tenant"),
                "membership": SchemaRef(ref="#/schemas/tenants.Membership"),
            },
        ),
    )
    ir = _base(policies={"tenants.Member": policy})
    assert validate_runtime_ir(ir).valid


def test_policy_rule_uses_only_consumer_declared_required_contexts() -> None:
    rule = _expr(
        {
            "operator": "equal",
            "left": {"context": "user", "path": ["id"]},
            "right": {"context": "tenant", "path": ["id"]},
        }
    )
    policy = Policy(
        group=GroupRef(ref="#/groups/tenants"),
        context=PolicyContext(
            requires={
                "user": SchemaRef(ref="#/schemas/users.User"),
                "tenant": SchemaRef(ref="#/schemas/tenants.Tenant"),
            }
        ),
        rule=ExpressionRef(ref="#/expressions/tenants.SameTenant"),
    )
    ir = _base(
        policies={"tenants.Member": policy},
        expressions={
            "tenants.SameTenant": Expression(group=GroupRef(ref="#/groups/tenants"), value=rule)
        },
    )
    assert validate_runtime_ir(ir).valid


def test_policy_rule_must_resolve_to_boolean() -> None:
    ir = _base(
        policies={
            "shared.Bad": Policy(
                group=GroupRef(ref="#/groups/shared"),
                rule=ExpressionRef(ref="#/expressions/shared.CurrentTime"),
            )
        },
        expressions={
            "shared.CurrentTime": Expression(
                group=GroupRef(ref="#/groups/shared"), value=_expr({"function": "now"})
            )
        },
    )
    result = validate_runtime_ir(ir)
    assert any(item.code == "ir.policy.rule_type_mismatch" for item in result.diagnostics)


def test_policy_context_pipeline_meaning_is_explicit_without_runtime_steps() -> None:
    authenticated = Policy(
        group=GroupRef(ref="#/groups/users"),
        context=PolicyContext(provides={"user": SchemaRef(ref="#/schemas/users.User")}),
    )
    resolve_tenant = Policy(
        group=GroupRef(ref="#/groups/tenants"),
        context=PolicyContext(
            requires={"tenantId": PrimitivePropertyRef(ref="#/properties/primitives/shared.Id")},
            provides={"tenant": SchemaRef(ref="#/schemas/tenants.Tenant")},
        ),
    )
    member = Policy(
        group=GroupRef(ref="#/groups/tenants"),
        context=PolicyContext(
            requires={
                "user": SchemaRef(ref="#/schemas/users.User"),
                "tenant": SchemaRef(ref="#/schemas/tenants.Tenant"),
            },
            provides={"membership": SchemaRef(ref="#/schemas/tenants.Membership")},
        ),
    )
    ir = _base(
        policies={
            "users.Authenticated": authenticated,
            "tenants.ResolveTenant": resolve_tenant,
            "tenants.Member": member,
        }
    )
    assert validate_runtime_ir(ir).valid
    assert authenticated.context is not None
    assert authenticated.context.provides is not None
    assert resolve_tenant.context is not None
    assert resolve_tenant.context.requires is not None
    assert member.context is not None
    assert member.context.requires is not None
    assert set(authenticated.context.provides) == {"user"}
    assert set(resolve_tenant.context.requires) == {"tenantId"}
    assert set(member.context.requires) == {"user", "tenant"}
