from __future__ import annotations

from collections.abc import Sequence

from dryv.engine.contracts.semantic import DryvIR, PolicyRef

from .refs import _registry_name


def _join_http_paths(*parts: str | None) -> str | None:
    present = [part for part in parts if part is not None and part != "/"]
    if not present:
        return "/" if any(part == "/" for part in parts) else None
    return "/" + "/".join(part.strip("/") for part in present)


def _group_lineage(ir: DryvIR, group_name: str) -> tuple[str, ...]:
    lineage: list[str] = []
    seen: set[str] = set()
    current = group_name
    while current in ir.groups and current not in seen:
        seen.add(current)
        lineage.append(current)
        parent = ir.groups[current].parent
        if parent is None:
            break
        parent_name = _registry_name(parent.ref, "groups")
        if parent_name is None or parent_name not in ir.groups:
            break
        current = parent_name
    lineage.reverse()
    return tuple(lineage)


def _effective_group_policies(ir: DryvIR, group_name: str) -> tuple[PolicyRef, ...]:
    by_ref: dict[str, PolicyRef] = {}
    for name in _group_lineage(ir, group_name):
        for policy in ir.groups[name].policies:
            by_ref[policy.ref] = policy
    return tuple(by_ref[ref] for ref in sorted(by_ref))


def _effective_group_http_root(ir: DryvIR, group_name: str) -> str | None:
    roots = []
    for name in _group_lineage(ir, group_name):
        facets = ir.groups[name].facets
        roots.append(None if facets is None or facets.http is None else facets.http.root)
    return _join_http_paths(*roots)


def _application_policies(ir: DryvIR, application_name: str) -> tuple[PolicyRef, ...]:
    application = ir.applications.get(application_name)
    return () if application is None else tuple(application.policies)


def _application_http_root(ir: DryvIR, application_name: str) -> str | None:
    application = ir.applications.get(application_name)
    if application is None or application.facets is None or application.facets.http is None:
        return None
    return application.facets.http.root


def _effective_scope_policies(
    ir: DryvIR,
    application_name: str,
    group_name: str | None = None,
    declaration_policies: Sequence[PolicyRef] = (),
) -> tuple[PolicyRef, ...]:
    by_ref = {item.ref: item for item in _application_policies(ir, application_name)}
    if group_name is not None:
        for item in _effective_group_policies(ir, group_name):
            by_ref[item.ref] = item
    for item in declaration_policies:
        by_ref[item.ref] = item
    return tuple(by_ref[ref] for ref in sorted(by_ref))


def _effective_scope_http_path(
    ir: DryvIR,
    application_name: str,
    group_name: str | None,
    path: str | None,
) -> str | None:
    return _join_http_paths(
        _application_http_root(ir, application_name),
        None if group_name is None else _effective_group_http_root(ir, group_name),
        path,
    )
