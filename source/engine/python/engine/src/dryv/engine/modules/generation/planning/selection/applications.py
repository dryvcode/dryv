from __future__ import annotations

from dataclasses import replace
from types import MappingProxyType

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.planning.models import PlanningError, SubjectIdentity
from dryv.engine.modules.generation.planning.resolution.references import semantic_references
from dryv.engine.modules.semantic.schemas import effective_storage_store

from .index import SemanticIndexes, SemanticSelectionIndex, subject_identity_from_ref


def application_closure(ir: DryvIR, names: set[str]) -> set[str]:
    result: set[str] = set()
    pending = list(names)
    while pending:
        name = pending.pop()
        if name in result:
            continue
        app = ir.applications.get(name)
        if app is None:
            raise PlanningError(
                "usage.application.missing", f"undefined semantic application {name}"
            )
        result.add(name)
        pending.extend(
            connection.application.ref.removeprefix("#/applications/")
            for connection in (*app.consumes, *(app.relays or ()))
        )
    return result


def _relay_types(indexes: SemanticIndexes, relays: frozenset[str]) -> set[SubjectIdentity]:
    """Bring in the named operation's wire types without granting its other group members."""
    pending: list[SubjectIdentity] = []
    for ref in relays:
        operation = indexes.ir.operations.get(ref.removeprefix("#/operations/"))
        if operation is None:
            continue
        for _, value in operation.value_refs():
            if (identity := subject_identity_from_ref(value.ref)) is not None:
                pending.append(identity)
        pending.extend(
            SubjectIdentity(subject="failure", ref=item.ref) for item in operation.failures
        )
    needed: set[SubjectIdentity] = set()
    while pending:
        current = pending.pop()
        if current in needed:
            continue
        needed.add(current)
        subject = indexes.selection.by_identity.get(current)
        if subject is not None:
            pending.extend(
                item
                for item in semantic_references(subject, indexes.ir)
                if item.subject == "schema" or item.subject.startswith("property.")
            )
    return needed


def scope_indexes(
    indexes: SemanticIndexes,
    app_name: str | None,
    operations: str,
    stores: set[str],
    *,
    relay_capable: bool = False,
) -> SemanticIndexes:
    ir = indexes.ir
    app = None if app_name is None else ir.applications.get(app_name)
    if app_name is not None and app is None:
        raise PlanningError(
            "usage.application.missing", f"undefined semantic application {app_name}"
        )
    if stores - ir.stores.keys():
        raise PlanningError(
            "usage.store.missing", f"undefined stores {sorted(stores - ir.stores.keys())}"
        )
    groups = set() if app is None else {group.ref for group in app.groups}
    operations_allowed = set() if app is None else {op.ref for op in app.provides}
    relays = (
        frozenset(item.operation.ref for item in app.relays or ())
        if app is not None and operations != "consumed"
        else frozenset()
    )
    needed = _relay_types(indexes, relays) if relay_capable else set()
    if relay_capable:
        operations_allowed.update(relays)
    if app is not None and operations in {"consumed", "all"}:
        if operations == "consumed":
            operations_allowed.clear()
        operations_allowed.update(connection.operation.ref for connection in app.consumes)
    durable = (
        {item.ref for item in app.execution.workflows}
        if app is not None and app.execution is not None and operations != "consumed"
        else set()
    )
    selected = []
    for subject in indexes.selection.subjects:
        identity = subject.identity
        if app is not None:
            if identity.subject == "operation":
                if identity.ref not in operations_allowed:
                    continue
            elif identity not in needed and indexes.ownership.group_for(identity) not in groups:
                continue
        if (
            stores
            and identity.subject == "schema"
            and effective_storage_store(ir, identity.ref.removeprefix("#/schemas/")) not in stores
        ):
            continue
        if identity.ref in relays:
            subject = replace(subject, relayed=True)
        if identity.ref in durable:
            subject = replace(subject, durable=True)
        selected.append(subject)
    selection = SemanticSelectionIndex(
        tuple(selected), MappingProxyType({subject.identity: subject for subject in selected})
    )
    return replace(indexes, selection=selection, relay_operations=relays)
