from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from types import MappingProxyType

from dryv.engine.contracts.generation.usage.packs import ActivationFilter, PackActivation
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
from dryv.engine.modules.generation.planning.models import PlanningError, SubjectIdentity
from dryv.engine.modules.generation.planning.resolution.references import semantic_references
from dryv.engine.modules.semantic.schemas import effective_storage_store

from .index import (
    IndexedSemanticSubject,
    SemanticIndexes,
    SemanticSelectionIndex,
    subject_identity_from_ref,
)
from .matching import classifier_facts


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


def _selection_store(ir: DryvIR, name: str) -> str | None:
    # A result belongs to its query's store without becoming a stored entity.
    source = ir.schemas[name].from_query
    if source is not None:
        query = ir.queries.get(source.query.ref.removeprefix("#/queries/"))
        if isinstance(query, TransactionQuery):
            return query.store.ref.removeprefix("#/stores/")
        if query is not None:
            name = query.root.ref.removeprefix("#/schemas/")
    return effective_storage_store(ir, name)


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
            and _selection_store(ir, identity.ref.removeprefix("#/schemas/")) not in stores
        ):
            continue
        if identity.ref in relays:
            subject = replace(subject, relayed=True)
        if identity.ref in durable:
            subject = replace(subject, durable=True)
        selected.append(subject)
    if app is not None:
        selected = _without_unused(indexes, selected)
    selection = SemanticSelectionIndex(
        tuple(selected), MappingProxyType({subject.identity: subject for subject in selected})
    )
    return replace(indexes, selection=selection, relay_operations=relays)


def _only_when_used(ir: DryvIR, identity: SubjectIdentity) -> bool:
    """A value or an abstract base means nothing on its own: it exists for what names it."""
    if identity.subject.startswith("property."):
        return True
    if identity.subject != "schema":
        return False
    return bool(ir.schemas[identity.ref.removeprefix("#/schemas/")].abstract)


def _without_unused(
    indexes: SemanticIndexes, selected: list[IndexedSemanticSubject]
) -> list[IndexedSemanticSubject]:
    """Drop the values and bases that a group holds but nothing the application has refers to."""
    pending = [item for item in selected if not _only_when_used(indexes.ir, item.identity)]
    used: set[SubjectIdentity] = set()
    while pending:
        for identity in _refers_to(indexes, pending.pop()):
            if identity in used:
                continue
            used.add(identity)
            if (subject := indexes.selection.by_identity.get(identity)) is not None:
                pending.append(subject)
    return [
        item
        for item in selected
        if not _only_when_used(indexes.ir, item.identity) or item.identity in used
    ]


# What a selected declaration may bring with it: the types and rules it names, never behaviour.
_FOLLOWS = ("schema", "expression", "policy", "failure", "event")


def _matching(indexes: SemanticIndexes, named: ActivationFilter) -> list[SubjectIdentity]:
    """The subjects a filter names: every key written holds, any one of its values will do."""
    groups = {f"#/groups/{name}" for name in named.group}
    features = {f"#/features/{name}" for name in named.feature}
    scopes = set(named.scope)

    def matches(subject: IndexedSemanticSubject) -> bool:
        facts = classifier_facts(subject)
        return (
            (not named.role or facts.role in named.role)
            and (not named.facet or bool(set(named.facet) & set(facts.facets)))
            and (not named.tags or bool(set(named.tags) & set(facts.tags)))
            and (not groups or indexes.ownership.group_for(subject.identity) in groups)
            and (not features or indexes.ownership.feature_for(subject.identity) in features)
            and (not scopes or indexes.ownership.scope_for(subject.identity) in scopes)
        )

    return [item.identity for item in indexes.selection.subjects if matches(item)]


def _refers_to(indexes: SemanticIndexes, subject: IndexedSemanticSubject) -> list[SubjectIdentity]:
    """The types and rules a declaration names, never behaviour."""
    return [
        item
        for item in semantic_references(subject, indexes.ir)
        if item.subject in _FOLLOWS or item.subject.startswith("property.")
    ]


def _keeping(indexes: SemanticIndexes, kept: set[SubjectIdentity]) -> SemanticIndexes:
    selected = tuple(item for item in indexes.selection.subjects if item.identity in kept)
    selection = SemanticSelectionIndex(
        selected, MappingProxyType({item.identity: item for item in selected})
    )
    return replace(indexes, selection=selection)


def _select_indexes(
    indexes: SemanticIndexes, activation: str, select: ActivationFilter
) -> SemanticIndexes:
    """Narrow one activation's subjects to its `select`, keeping what those subjects refer to."""
    pending = _matching(indexes, select)
    if not pending:
        raise PlanningError(
            "usage.select.empty",
            f"pack {activation!r}: select matches nothing in what its application gives it",
        )
    kept: set[SubjectIdentity] = set()
    while pending:
        current = pending.pop()
        subject = indexes.selection.by_identity.get(current)
        if current in kept or subject is None:
            continue
        kept.add(current)
        pending.extend(_refers_to(indexes, subject))
    return _keeping(indexes, kept)


def _exclude_indexes(
    indexes: SemanticIndexes, activation: str, exclude: ActivationFilter
) -> SemanticIndexes:
    """Remove what `exclude` names; nothing that stays may refer to it."""
    removed = set(_matching(indexes, exclude))
    if not removed:
        raise PlanningError(
            "usage.exclude.empty",
            f"pack {activation!r}: exclude matches nothing in what its application gives it",
        )
    for subject in indexes.selection.subjects:
        if subject.identity in removed:
            continue
        if needed := sorted(item.ref for item in _refers_to(indexes, subject) if item in removed):
            raise PlanningError(
                "usage.exclude.referenced",
                f"pack {activation!r}: {subject.identity.ref} refers to {needed[0]}, "
                "which exclude removes",
            )
    return _keeping(indexes, {item.identity for item in indexes.selection.subjects} - removed)


def activation_indexes(
    indexes: SemanticIndexes,
    app_name: str | None,
    name: str,
    activation: PackActivation,
    stores: Iterable[str],
    *,
    relay_capable: bool,
) -> SemanticIndexes:
    """What one pack activation sees: its application's share, narrowed by `select` and `exclude`."""
    wanted = set(stores)
    if activation.store is not None:
        wanted = {activation.store.ref.removeprefix("#/stores/")}
    scoped = scope_indexes(
        indexes, app_name, activation.operations, wanted, relay_capable=relay_capable
    )
    if activation.select is not None:
        scoped = _select_indexes(scoped, name, activation.select)
    if activation.exclude is not None:
        scoped = _exclude_indexes(scoped, name, activation.exclude)
    return scoped
