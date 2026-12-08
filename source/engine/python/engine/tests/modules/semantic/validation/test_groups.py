from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR, Group, GroupRef, Info, Policy, PolicyRef
from dryv.engine.contracts.semantic.foundation.scopes import HttpScope, ScopeFacets
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.serialization import serialize_ir_json
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.modules.semantic.validation.common.scopes import (
    _effective_group_http_root,
    _effective_group_policies,
)


def _ir(*, groups: dict[str, Group]) -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="groups",
        info=Info(title="Groups", version="1"),
        groups=groups,
        policies={
            "shared.Authenticated": Policy(
                group=GroupRef(ref="#/groups/shared"), description="Authenticated"
            ),
            "shared.Licensed": Policy(
                group=GroupRef(ref="#/groups/shared"), description="Licensed"
            ),
        },
    )


def test_group_is_a_semantic_scope_with_policies_and_http_root() -> None:
    group = Group(
        description="User capabilities",
        policies=[
            PolicyRef(ref="#/policies/shared.Authenticated"),
            PolicyRef(ref="#/policies/shared.Authenticated"),
        ],
        facets=ScopeFacets(http=HttpScope(root="/users")),
    )

    assert group.description == "User capabilities"
    assert [item.ref for item in group.policies] == ["#/policies/shared.Authenticated"]
    assert group.facets is not None
    assert group.facets.http is not None
    assert group.facets.http.root == "/users"


def test_parent_group_scope_accumulates_policies_and_http_root() -> None:
    ir = _ir(
        groups={
            "admin": Group(
                policies=[PolicyRef(ref="#/policies/shared.Licensed")],
                facets=ScopeFacets(http=HttpScope(root="/admin")),
            ),
            "users": Group(
                parent=GroupRef(ref="#/groups/admin"),
                policies=[PolicyRef(ref="#/policies/shared.Authenticated")],
                facets=ScopeFacets(http=HttpScope(root="/users")),
            ),
        }
    )

    assert _effective_group_http_root(ir, "users") == "/admin/users"
    assert [item.ref for item in _effective_group_policies(ir, "users")] == [
        "#/policies/shared.Authenticated",
        "#/policies/shared.Licensed",
    ]


def test_group_parent_and_policy_references_must_resolve() -> None:
    ir = _ir(
        groups={
            "users": Group(
                parent=GroupRef(ref="#/groups/missing"),
                policies=[PolicyRef(ref="#/policies/shared.Missing")],
            )
        }
    )
    codes = {item.code for item in validate_runtime_ir(ir).diagnostics}
    assert "ir.group.unresolved_reference" in codes
    assert "ir.policy.unresolved_reference" in codes


def test_group_rejects_self_parent_and_parent_cycles() -> None:
    self_parent = _ir(groups={"users": Group(parent=GroupRef(ref="#/groups/users"))})
    assert any(
        item.code == "ir.group.self_parent" for item in validate_runtime_ir(self_parent).diagnostics
    )

    cycle = _ir(
        groups={
            "admin": Group(parent=GroupRef(ref="#/groups/users")),
            "users": Group(parent=GroupRef(ref="#/groups/admin")),
        }
    )
    assert any(item.code == "ir.group.cycle" for item in validate_runtime_ir(cycle).diagnostics)


def test_group_name_can_have_explicit_components() -> None:
    ir = _ir(groups={"admin.users": Group()})
    assert not any(
        item.code == "ir.group.invalid_name" for item in validate_runtime_ir(ir).diagnostics
    )


def test_group_scope_metadata_round_trips() -> None:
    original = _ir(
        groups={
            "users": Group(
                description="User capabilities",
                policies=[PolicyRef(ref="#/policies/shared.Authenticated")],
                facets=ScopeFacets(http=HttpScope(root="/users")),
            )
        }
    )
    loaded = loads(serialize_ir_json(original), format=DocumentFormat.JSON)
    assert loaded == original
