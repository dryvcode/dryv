from __future__ import annotations

from dryv.engine.contracts.semantic import (
    Application,
    DryvIR,
    Group,
    GroupRef,
    Info,
    Policy,
    PolicyRef,
    SurfaceRef,
)
from dryv.engine.contracts.semantic.foundation.scopes import HttpScope, ScopeFacets
from dryv.engine.modules.semantic.loading import DocumentFormat, loads
from dryv.engine.modules.semantic.serialization import serialize_ir_json
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.modules.semantic.validation.common.scopes import (
    _effective_scope_http_path,
    _effective_scope_policies,
)


def _base_ir(application: Application, *, groups: dict[str, Group]) -> DryvIR:
    return DryvIR(
        version="dryv.ir/v1alpha1",
        key="app-scope",
        info=Info(title="Application scope", version="1"),
        groups=groups,
        policies={
            "shared.Authenticated": Policy(
                group=GroupRef(ref="#/groups/shared"), description="Authenticated"
            ),
            "shared.Licensed": Policy(
                group=GroupRef(ref="#/groups/shared"), description="Licensed"
            ),
            "shared.Available": Policy(
                group=GroupRef(ref="#/groups/shared"), description="Available"
            ),
        },
        applications={"catalog": application},
    )


def test_application_is_top_semantic_scope() -> None:
    application = Application(
        description="Catalog",
        groups=[GroupRef(ref="#/groups/users"), GroupRef(ref="#/groups/users")],
        policies=[
            PolicyRef(ref="#/policies/shared.Available"),
            PolicyRef(ref="#/policies/shared.Available"),
        ],
        facets=ScopeFacets(http=HttpScope(root="/api")),
    )

    assert [item.ref for item in application.groups] == ["#/groups/users"]
    assert [item.ref for item in application.policies] == ["#/policies/shared.Available"]
    assert application.facets is not None
    assert application.facets.http is not None
    assert application.facets.http.root == "/api"


def test_app_parent_group_child_group_scope_accumulates_deterministically() -> None:
    groups = {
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
    application = Application(
        groups=[GroupRef(ref="#/groups/users")],
        policies=[PolicyRef(ref="#/policies/shared.Available")],
        facets=ScopeFacets(http=HttpScope(root="/api")),
    )
    ir = _base_ir(application, groups=groups)

    assert _effective_scope_http_path(ir, "catalog", "users", "/{id}") == "/api/admin/users/{id}"
    assert [item.ref for item in _effective_scope_policies(ir, "catalog", "users")] == [
        "#/policies/shared.Authenticated",
        "#/policies/shared.Available",
        "#/policies/shared.Licensed",
    ]


def test_application_group_and_policy_refs_must_resolve() -> None:
    application = Application(
        groups=[GroupRef(ref="#/groups/missing")],
        policies=[PolicyRef(ref="#/policies/shared.Missing")],
    )
    result = validate_runtime_ir(_base_ir(application, groups={}))
    codes = {item.code for item in result.diagnostics}
    assert "ir.group.unresolved_reference" in codes
    assert "ir.policy.unresolved_reference" in codes


def test_application_preserves_surface_refs_without_removed_memberships() -> None:
    application = Application(surfaces=[SurfaceRef(ref="#/surfaces/web")])
    dumped = application.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "features" not in dumped
    assert "presentations" not in dumped
    assert dumped["surfaces"] == [{"$ref": "#/surfaces/web"}]


def test_application_scope_round_trips_without_materializing_effective_values() -> None:
    groups = {"users": Group(facets=ScopeFacets(http=HttpScope(root="/users")))}
    original = _base_ir(
        Application(
            description="Catalog",
            groups=[GroupRef(ref="#/groups/users")],
            policies=[PolicyRef(ref="#/policies/shared.Available")],
            facets=ScopeFacets(http=HttpScope(root="/api")),
        ),
        groups=groups,
    )
    loaded = loads(serialize_ir_json(original), format=DocumentFormat.JSON)
    assert loaded == original
    dumped = loaded.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert dumped["applications"]["catalog"]["facets"]["http"]["root"] == "/api"
    assert dumped["groups"]["users"]["facets"]["http"]["root"] == "/users"
