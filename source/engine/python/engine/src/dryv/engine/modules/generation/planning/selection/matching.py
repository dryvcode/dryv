from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from dryv.engine.contracts.generation.packs import Selection, SelectionFilterClause
from dryv.engine.contracts.generation.packs.selection import (
    SUBJECT_FACETS,
    SUBJECT_KINDS,
    SUBJECT_ROLES,
)
from dryv.engine.contracts.semantic import (
    CliSurface,
    DesktopSurface,
    EmbeddedSurface,
    Event,
    MobileSurface,
    Operation,
    Policy,
    Schema,
    SemanticMetadata,
    View,
    WebSurface,
    Workflow,
)
from dryv.engine.contracts.semantic.definitions.properties import FileProperty
from dryv.engine.modules.generation.planning.models import PlanningError

from .index import IndexedSemanticSubject


@dataclass(frozen=True, slots=True)
class SubjectClassifierFacts:
    tags_supported: bool
    tags: tuple[str, ...]
    role_supported: bool
    role: str | None
    facet_supported: bool
    facets: tuple[str, ...]
    kind_supported: bool
    kind: str | None


def validate_selection_capabilities(selection: Selection) -> None:
    """Every classifier the pack contract accepts is representable in Runtime IR (decision 0012).

    Subject/classifier compatibility is enforced by the pack ``Selection`` contract itself, so
    there is nothing left for the planner to reject here.
    """

    del selection


_SURFACE_KINDS: tuple[tuple[type[object], str], ...] = (
    (WebSurface, "web"),
    (MobileSurface, "mobile"),
    (DesktopSurface, "desktop"),
    (CliSurface, "cli"),
    (EmbeddedSurface, "embedded"),
)


def classifier_facts(subject: IndexedSemanticSubject) -> SubjectClassifierFacts:
    item = subject.item
    kind_name = subject.identity.subject
    tags = tuple(item.tags or ()) if isinstance(item, SemanticMetadata) else ()

    role: str | None = None
    if isinstance(item, (Schema, Operation, View, Policy, Event, Workflow)):
        role = item.role

    facets: tuple[str, ...] = ()
    if isinstance(item, Schema):
        facets = ("storage",) if item.facets is not None and item.facets.storage is not None else ()
    elif isinstance(item, Operation):
        facets = tuple(
            name
            for name, value in (
                ("http", item.facets.http),
                ("websocket", item.facets.websocket),
                ("rpc", item.facets.rpc),
                ("schedule", item.facets.schedule),
            )
            if value is not None
        )

    surface_kind = next((name for cls, name in _SURFACE_KINDS if isinstance(item, cls)), None)

    return SubjectClassifierFacts(
        tags_supported=isinstance(item, SemanticMetadata),
        tags=tags,
        role_supported=kind_name in SUBJECT_ROLES,
        role=role,
        facet_supported=kind_name in SUBJECT_FACETS,
        facets=facets,
        kind_supported=kind_name in SUBJECT_KINDS,
        kind=surface_kind,
    )


def _requested_values(value: str | Sequence[str] | None) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(value)


def _predicates(
    subject: IndexedSemanticSubject,
    clause: SelectionFilterClause,
    *,
    bucket: str,
) -> dict[str, bool]:
    facts = classifier_facts(subject)
    predicates: dict[str, bool] = {}

    if clause.durable is not None:
        predicates["durable"] = clause.durable == subject.durable
    item = subject.item
    if clause.persistent is not None and isinstance(item, Operation):
        predicates["persistent"] = clause.persistent == (
            item.query is not None
            or item.mutation is not None
            or (item.effects is not None and item.effects.transaction == "participant")
        )
    if clause.live is not None and isinstance(item, Event):
        predicates["live"] = clause.live == (item.live is not None)
    if clause.file is not None:
        predicates["file"] = clause.file == isinstance(item, FileProperty)
    if isinstance(item, Schema):
        if clause.present_nullable is not None:
            predicates["present_nullable"] = clause.present_nullable == any(
                field.optional and field.nullable for field in item.fields.values()
            )
        if clause.bounded_items is not None:
            predicates["bounded_items"] = clause.bounded_items == any(
                field.array is not None and (field.array.min or field.array.max is not None)
                for field in item.fields.values()
            )
    if clause.background is not None:
        predicates["background"] = isinstance(subject.item, Operation) and clause.background == (
            subject.item.execution.job is not None
        )
    if clause.relayed is not None:
        predicates["relayed"] = clause.relayed == subject.relayed
    if clause.tags is not None:
        if not facts.tags_supported:
            raise PlanningError(
                "planner.selection.classifier_unavailable",
                (
                    f"{subject.identity.subject} subject {subject.identity.stable_id!r} cannot "
                    "represent the locked tags classifier in the current Runtime IR"
                ),
            )
        requested = set(clause.tags)
        actual = set(facts.tags)
        if bucket == "all":
            predicates["tags"] = requested.issubset(actual)
        else:
            predicates["tags"] = bool(requested & actual)

    if clause.role is not None:
        if not facts.role_supported:
            raise PlanningError(
                "planner.selection.classifier_unavailable",
                (
                    f"{subject.identity.subject} subject {subject.identity.stable_id!r} cannot "
                    "represent the locked role classifier in the current Runtime IR"
                ),
            )
        predicates["role"] = facts.role is not None and facts.role in _requested_values(clause.role)

    if clause.facet is not None:
        if not facts.facet_supported:
            raise PlanningError(
                "planner.selection.classifier_unavailable",
                (
                    f"{subject.identity.subject} subject {subject.identity.stable_id!r} cannot "
                    "represent the locked facet classifier in the current Runtime IR"
                ),
            )
        requested_facets = set(_requested_values(clause.facet))
        predicates["facet"] = bool(requested_facets & set(facts.facets))

    if clause.kind is not None:
        if not facts.kind_supported:
            raise PlanningError(
                "planner.selection.classifier_unavailable",
                (
                    f"{subject.identity.subject} subject {subject.identity.stable_id!r} cannot "
                    "represent the locked kind classifier in the current Runtime IR"
                ),
            )
        predicates["kind"] = facts.kind is not None and facts.kind in _requested_values(clause.kind)

    return predicates


def failed_predicate(subject: IndexedSemanticSubject, selection: Selection) -> str | None:
    """The first filter predicate that keeps a subject of the selected type out.

    `all.<classifier>` did not hold, no predicate of `any` held, or `not.<classifier>` did.
    """
    if selection.filter is None:
        return None

    if selection.filter.all is not None:
        predicates = _predicates(subject, selection.filter.all, bucket="all")
        for classifier, held in predicates.items():
            if not held:
                return f"all.{classifier}"

    if selection.filter.any is not None:
        predicates = _predicates(subject, selection.filter.any, bucket="any")
        if not any(predicates.values()):
            return "any"

    if selection.filter.not_ is not None:
        predicates = _predicates(subject, selection.filter.not_, bucket="not")
        for classifier, held in predicates.items():
            if held:
                return f"not.{classifier}"

    return None


def matches_selection(subject: IndexedSemanticSubject, selection: Selection) -> bool:
    return (
        subject.identity.subject == selection.subject
        and failed_predicate(subject, selection) is None
    )


def matched_subjects(
    selection: Selection,
    subjects: tuple[IndexedSemanticSubject, ...],
) -> tuple[IndexedSemanticSubject, ...]:
    validate_selection_capabilities(selection)
    return tuple(
        subject
        for subject in subjects
        if subject.identity.subject == selection.subject and matches_selection(subject, selection)
    )
