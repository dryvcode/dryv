from __future__ import annotations

from dryv.engine.contracts.semantic import (
    Application,
    DryvIR,
    Group,
    GroupRef,
    Info,
    Policy,
    PolicyRef,
)
from dryv.engine.contracts.semantic.foundation.scopes import HttpScope, ScopeFacets
from dryv.engine.modules.semantic.validation import inspect_runtime_ir


def test_inspection_exposes_group_and_application_effective_scope_meaning() -> None:
    ir = DryvIR(
        version="dryv.ir/v1alpha1",
        key="scope-inspection",
        info=Info(title="Scope inspection", version="1"),
        groups={
            "admin": Group(
                description="Administrative scope",
                policies=[PolicyRef(ref="#/policies/shared.Licensed")],
                facets=ScopeFacets(http=HttpScope(root="/admin")),
            ),
            "users": Group(
                parent=GroupRef(ref="#/groups/admin"),
                description="User scope",
                policies=[PolicyRef(ref="#/policies/shared.Authenticated")],
                facets=ScopeFacets(http=HttpScope(root="/users")),
            ),
        },
        policies={
            "shared.Licensed": Policy(group=GroupRef(ref="#/groups/shared")),
            "shared.Authenticated": Policy(group=GroupRef(ref="#/groups/shared")),
            "shared.Available": Policy(group=GroupRef(ref="#/groups/shared")),
        },
        applications={
            "catalog": Application(
                groups=[GroupRef(ref="#/groups/users")],
                policies=[PolicyRef(ref="#/policies/shared.Available")],
                facets=ScopeFacets(http=HttpScope(root="/api")),
            )
        },
    )

    inspection = inspect_runtime_ir(ir)
    users = next(item for item in inspection.group_scopes if item.group.ref == "#/groups/users")
    assert users.description == "User scope"
    assert [item.ref for item in users.lineage] == ["#/groups/admin", "#/groups/users"]
    assert [item.ref for item in users.effective_policies] == [
        "#/policies/shared.Authenticated",
        "#/policies/shared.Licensed",
    ]
    assert users.effective_http_root == "/admin/users"

    app_users = next(
        item
        for item in inspection.application_scopes
        if item.application.ref == "#/applications/catalog" and item.group is not None
    )
    assert [item.ref for item in app_users.effective_policies] == [
        "#/policies/shared.Authenticated",
        "#/policies/shared.Available",
        "#/policies/shared.Licensed",
    ]
    assert app_users.effective_http_root == "/api/admin/users"
