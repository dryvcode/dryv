from __future__ import annotations

from dryv.engine.contracts.semantic import (
    ApplicationScopeInspection,
    DryvIR,
    Group,
    GroupRef,
    GroupScopeInspection,
    HttpScope,
    Info,
    Policy,
    PolicyContext,
    ScopeFacets,
    qualify,
)
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from tests.support.ownership import TEST_GROUP, owner_groups


def test_first_four_contract_surface_is_public() -> None:
    assert qualify("users", "Authenticated") == "users.Authenticated"
    assert PolicyContext().requires is None
    assert PolicyContext().provides is None
    assert ScopeFacets(http=HttpScope(root="/api")).http is not None
    assert GroupScopeInspection(group=GroupRef(ref="#/groups/users")).group.ref == "#/groups/users"
    assert ApplicationScopeInspection.model_fields["application"] is not None


def test_unqualified_policy_name_is_invalid() -> None:
    ir = DryvIR(
        groups=owner_groups(),
        version="dryv.ir/v1alpha1",
        key="invalid-policy",
        info=Info(title="Invalid policy", version="1"),
        policies={"Authenticated": Policy(group=TEST_GROUP)},
    )
    result = validate_runtime_ir(ir)
    assert not result.valid
    assert any(item.code == "ir.policy.invalid_name" for item in result.diagnostics)


def test_qualified_policy_identity_must_agree_with_group_reference() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="policy-group",
        info=Info(title="Policy group", version="1"),
        groups={**owner_groups(), "users": Group(), "orders": Group()},
        policies={
            "users.Member": Policy(group=GroupRef(ref="#/groups/orders")),
        },
    )
    result = validate_runtime_ir(ir)
    assert any(item.code == "ir.policy.group_mismatch" for item in result.diagnostics)
