from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.foundation.refs import ApplicationRef, GroupRef
from dryv.engine.contracts.semantic.inspection.models import (
    ApplicationScopeInspection,
    GroupScopeInspection,
)
from dryv.engine.modules.semantic.validation.common.refs import _registry_name
from dryv.engine.modules.semantic.validation.common.scopes import (
    _application_http_root,
    _application_policies,
    _effective_group_http_root,
    _effective_group_policies,
    _effective_scope_http_path,
    _effective_scope_policies,
    _group_lineage,
)


def _inspect_group_scopes(ir: DryvIR) -> list[GroupScopeInspection]:
    result: list[GroupScopeInspection] = []
    for name, group in sorted(ir.groups.items()):
        declared_http_root = (
            None if group.facets is None or group.facets.http is None else group.facets.http.root
        )
        result.append(
            GroupScopeInspection(
                group=GroupRef(ref=f"#/groups/{name}"),
                parent=group.parent,
                description=group.description,
                policies=list(group.policies),
                http_root=declared_http_root,
                lineage=[GroupRef(ref=f"#/groups/{item}") for item in _group_lineage(ir, name)],
                effective_policies=list(_effective_group_policies(ir, name)),
                effective_http_root=_effective_group_http_root(ir, name),
            )
        )
    return result


def _inspect_application_scopes(ir: DryvIR) -> list[ApplicationScopeInspection]:
    result: list[ApplicationScopeInspection] = []
    for name, application in sorted(ir.applications.items()):
        application_ref = ApplicationRef(ref=f"#/applications/{name}")
        result.append(
            ApplicationScopeInspection(
                application=application_ref,
                description=application.description,
                effective_policies=list(_application_policies(ir, name)),
                effective_http_root=_application_http_root(ir, name),
            )
        )
        for group_ref in application.groups:
            group_name = _registry_name(group_ref.ref, "groups")
            if group_name is None or group_name not in ir.groups:
                continue
            result.append(
                ApplicationScopeInspection(
                    application=application_ref,
                    description=application.description,
                    group=group_ref,
                    effective_policies=list(_effective_scope_policies(ir, name, group_name)),
                    effective_http_root=_effective_scope_http_path(ir, name, group_name, None),
                )
            )
    return result


def _inspect_scopes(
    ir: DryvIR,
) -> tuple[list[GroupScopeInspection], list[ApplicationScopeInspection]]:
    return _inspect_group_scopes(ir), _inspect_application_scopes(ir)
