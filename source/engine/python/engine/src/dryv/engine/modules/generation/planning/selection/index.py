from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TypeAlias

from dryv.engine.contracts.generation.packs import SelectionSubject
from dryv.engine.contracts.semantic import (
    BooleanProperty,
    CliSurface,
    CollectPart,
    CompositeProperty,
    DesktopSurface,
    DryvIR,
    EmbeddedSurface,
    EnumProperty,
    Event,
    Expression,
    Failure,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    InvokePart,
    LiteralProperty,
    MobileSurface,
    NumberProperty,
    Operation,
    Policy,
    PresentPart,
    PropertyDefinitionBase,
    RecordProperty,
    Schema,
    StringProperty,
    TemporalProperty,
    TupleProperty,
    UnionProperty,
    View,
    WebSurface,
    Workflow,
)
from dryv.engine.contracts.semantic.definitions.properties import FileProperty, JsonProperty
from dryv.engine.contracts.semantic.foundation.refs import Reference
from dryv.engine.modules.generation.memo import ObjectMemo
from dryv.engine.modules.generation.planning.models import PlanningError, SubjectIdentity
from dryv.engine.modules.semantic.ownership import iter_owned_declarations
from dryv.engine.work_counters import INDEX_BUILD, count

SelectableSemanticItem: TypeAlias = (
    StringProperty
    | NumberProperty
    | BooleanProperty
    | FileProperty
    | JsonProperty
    | EnumProperty
    | CompositeProperty
    | LiteralProperty
    | UnionProperty
    | RecordProperty
    | TupleProperty
    | GenericDefinitionProperty
    | GenericApplicationProperty
    | TemporalProperty
    | Schema
    | Expression
    | Policy
    | Failure
    | Event
    | Operation
    | View
    | PresentPart
    | CollectPart
    | InvokePart
    | Workflow
    | WebSurface
    | MobileSurface
    | DesktopSurface
    | CliSurface
    | EmbeddedSurface
)


@dataclass(frozen=True, slots=True)
class IndexedSemanticSubject:
    identity: SubjectIdentity
    item: SelectableSemanticItem
    relayed: bool = False
    durable: bool = False


@dataclass(frozen=True, slots=True)
class SemanticSelectionIndex:
    subjects: tuple[IndexedSemanticSubject, ...]
    by_identity: Mapping[SubjectIdentity, IndexedSemanticSubject]

    def for_subject(self, subject: SelectionSubject) -> tuple[IndexedSemanticSubject, ...]:
        return tuple(item for item in self.subjects if item.identity.subject == subject)

    def resolve(self, identity: SubjectIdentity) -> IndexedSemanticSubject:
        item = self.by_identity.get(identity)
        if item is None:
            raise PlanningError(
                "planner.selection.subject_missing",
                f"canonical subject {identity.stable_id!r} is not present in Runtime IR",
            )
        return item


@dataclass(frozen=True, slots=True)
class OwnershipIndexes:
    feature_by_subject: Mapping[SubjectIdentity, str]
    group_by_subject: Mapping[SubjectIdentity, str]
    group_by_feature: Mapping[str, str]

    scope_by_feature: Mapping[str, str]

    def scope_for(self, subject: SubjectIdentity) -> str | None:
        feature = self.feature_for(subject)
        return self.scope_by_feature.get(feature) if feature else None

    def feature_for(self, subject: SubjectIdentity) -> str | None:
        return self.feature_by_subject.get(subject)

    def group_for(self, subject: SubjectIdentity) -> str | None:
        return self.group_by_subject.get(subject)

    def group_for_feature(self, feature_ref: str) -> str | None:
        return self.group_by_feature.get(feature_ref)


@dataclass(frozen=True, slots=True)
class SemanticIndexes:
    ir: DryvIR
    selection: SemanticSelectionIndex
    ownership: OwnershipIndexes
    relay_operations: frozenset[str] = frozenset()
    # Each base-extending operation, group and feature ref with its parents, nearest first.
    lineage: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def subject_identity_from_ref(value: str) -> SubjectIdentity | None:
    prefixes: tuple[tuple[str, SelectionSubject], ...] = (
        ("#/properties/primitives/", "property.primitive"),
        ("#/properties/enums/", "property.enum"),
        ("#/properties/composites/", "property.composite"),
        ("#/properties/literals/", "property.literal"),
        ("#/properties/unions/", "property.union"),
        ("#/properties/records/", "property.record"),
        ("#/properties/tuples/", "property.tuple"),
        ("#/properties/generics/", "property.generic"),
        ("#/properties/temporal/", "property.temporal"),
        ("#/schemas/", "schema"),
        ("#/expressions/", "expression"),
        ("#/policies/", "policy"),
        ("#/failures/", "failure"),
        ("#/events/", "event"),
        ("#/operations/", "operation"),
        ("#/views/", "view"),
        ("#/workflows/", "workflow"),
        ("#/surfaces/", "surface"),
    )
    for prefix, subject in prefixes:
        if value.startswith(prefix):
            identity = value.removeprefix(prefix)
            if identity and "/" not in identity:
                return SubjectIdentity(subject=subject, ref=value)
            return None
    return None


def subject_identity_from_reference(reference: Reference) -> SubjectIdentity | None:
    return subject_identity_from_ref(reference.ref)


def _direct_group(
    subject: IndexedSemanticSubject,
    views_by_ref: Mapping[str, View],
) -> str | None:
    item = subject.item
    if subject.identity.subject == "view.part":
        view = views_by_ref.get(subject.identity.ref)
        return view.group.ref if view is not None else None
    if isinstance(
        item, (PropertyDefinitionBase, Schema, Policy, Failure, Event, Operation, View, Workflow)
    ):
        return item.group.ref
    if isinstance(item, (WebSurface, MobileSurface, DesktopSurface, CliSurface, EmbeddedSurface)):
        return item.group.ref if item.group is not None else None
    return None


def _add_registry(
    target: list[IndexedSemanticSubject],
    subject: SelectionSubject,
    prefix: str,
    registry: Mapping[str, SelectableSemanticItem],
) -> None:
    for key, item in sorted(registry.items()):
        target.append(
            IndexedSemanticSubject(
                identity=SubjectIdentity(subject=subject, ref=f"{prefix}{key}"),
                item=item,
            )
        )


def _selection_index(ir: DryvIR) -> SemanticSelectionIndex:
    subjects: list[IndexedSemanticSubject] = []
    _add_registry(
        subjects,
        "property.primitive",
        "#/properties/primitives/",
        ir.properties.primitives,
    )
    _add_registry(subjects, "property.enum", "#/properties/enums/", ir.properties.enums)
    _add_registry(
        subjects,
        "property.composite",
        "#/properties/composites/",
        ir.properties.composites,
    )
    _add_registry(subjects, "property.literal", "#/properties/literals/", ir.properties.literals)
    _add_registry(subjects, "property.union", "#/properties/unions/", ir.properties.unions)
    _add_registry(subjects, "property.record", "#/properties/records/", ir.properties.records)
    _add_registry(subjects, "property.tuple", "#/properties/tuples/", ir.properties.tuples)
    _add_registry(subjects, "property.generic", "#/properties/generics/", ir.properties.generics)
    _add_registry(subjects, "property.temporal", "#/properties/temporal/", ir.properties.temporal)
    _add_registry(subjects, "schema", "#/schemas/", ir.schemas)
    _add_registry(subjects, "expression", "#/expressions/", ir.expressions)
    _add_registry(subjects, "policy", "#/policies/", ir.policies)
    _add_registry(subjects, "failure", "#/failures/", ir.failures)
    _add_registry(subjects, "event", "#/events/", ir.events)
    _add_registry(subjects, "operation", "#/operations/", ir.operations)

    for key, view in sorted(ir.views.items()):
        view_ref = f"#/views/{key}"
        subjects.append(
            IndexedSemanticSubject(
                identity=SubjectIdentity(subject="view", ref=view_ref),
                item=view,
            )
        )
        for part_name, part in sorted(view.parts.items()):
            subjects.append(
                IndexedSemanticSubject(
                    identity=SubjectIdentity(
                        subject="view.part",
                        ref=view_ref,
                        part=part_name,
                    ),
                    item=part,
                )
            )

    _add_registry(subjects, "workflow", "#/workflows/", ir.workflows)
    _add_registry(subjects, "surface", "#/surfaces/", ir.surfaces)

    ordered = tuple(sorted(subjects, key=lambda item: item.identity.sort_key))
    lookup = MappingProxyType({item.identity: item for item in ordered})
    return SemanticSelectionIndex(subjects=ordered, by_identity=lookup)


def _feature_ownership(
    ir: DryvIR,
    selection: SemanticSelectionIndex,
) -> tuple[Mapping[SubjectIdentity, str], Mapping[str, str]]:
    """Derive Feature membership from each declaration's authored ``feature`` owner."""

    group_by_feature = {
        f"#/features/{feature_key}": feature.group.ref
        for feature_key, feature in sorted(ir.features.items())
    }

    feature_by_subject: dict[SubjectIdentity, str] = {}
    for declaration in iter_owned_declarations(ir):
        if declaration.feature is None:
            continue
        identity = subject_identity_from_ref(declaration.ref)
        if identity is not None:
            feature_by_subject[identity] = declaration.feature.ref

    for subject in selection.subjects:
        if subject.identity.subject != "view.part":
            continue
        owner_view = SubjectIdentity(subject="view", ref=subject.identity.ref)
        owner_feature_ref = feature_by_subject.get(owner_view)
        if owner_feature_ref is not None:
            feature_by_subject[subject.identity] = owner_feature_ref

    return MappingProxyType(feature_by_subject), MappingProxyType(group_by_feature)


def _group_ownership(
    ir: DryvIR,
    selection: SemanticSelectionIndex,
    feature_by_subject: Mapping[SubjectIdentity, str],
    group_by_feature: Mapping[str, str],
) -> Mapping[SubjectIdentity, str]:
    views_by_ref = MappingProxyType(
        {f"#/views/{key}": view for key, view in sorted(ir.views.items())}
    )
    groups: dict[SubjectIdentity, str] = {}

    for subject in selection.subjects:
        direct = _direct_group(subject, views_by_ref)
        feature_ref = feature_by_subject.get(subject.identity)
        inherited = group_by_feature.get(feature_ref) if feature_ref is not None else None
        if direct is not None and inherited is not None and direct != inherited:
            raise PlanningError(
                "planner.group_ownership.conflict",
                (
                    f"canonical subject {subject.identity.stable_id!r} declares group {direct!r} "
                    f"but its owning feature belongs to {inherited!r}"
                ),
            )
        resolved = direct or inherited
        if resolved is not None:
            groups[subject.identity] = resolved

    return MappingProxyType(groups)


def _module_owners(ir: DryvIR) -> Mapping[str, str]:
    from dryv.engine.modules.generation.planning.resolution.naming import name_variants

    scopes: dict[str, str] = {}
    siblings: dict[tuple[str, str, str], tuple[str, str]] = {}

    def register(group: str, parent: str, name: str, kind: str, feature: str) -> None:
        key = group, parent, name_variants(name).snake
        previous = siblings.setdefault(key, (kind, feature))
        if previous != (kind, feature) and not (
            kind == "scope"
            and previous[0] == kind
            and ir.features[previous[1]].module_scope == name
        ):
            raise PlanningError(
                "planner.owner.collision",
                f"{group}: {previous[0]} of #/features/{previous[1]} and {kind} of "
                f"#/features/{feature} normalize to the same sibling {key[2]!r}",
            )

    for name, item in sorted(ir.features.items()):
        group = reference_name(item.group.ref)
        if item.module_scope:
            register(group, "", item.module_scope, "scope", name)
            scopes[f"#/features/{name}"] = f"{group}.{item.module_scope}"
        register(group, item.module_scope or "", name, "feature", name)
    return MappingProxyType(scopes)


def _build_semantic_indexes(ir: DryvIR) -> SemanticIndexes:
    count(INDEX_BUILD)
    selection = _selection_index(ir)
    feature_by_subject, group_by_feature = _feature_ownership(ir, selection)
    group_by_subject = _group_ownership(
        ir,
        selection,
        feature_by_subject,
        group_by_feature,
    )
    return SemanticIndexes(
        ir=ir,
        selection=selection,
        ownership=OwnershipIndexes(
            feature_by_subject=feature_by_subject,
            group_by_subject=group_by_subject,
            group_by_feature=group_by_feature,
            scope_by_feature=_module_owners(ir),
        ),
    )


# Planning, context projection and the trace fingerprints each ask for the indexes of the same IR; the loader
# shares one frozen IR per request, so one set of indexes serves all three.
build_semantic_indexes = ObjectMemo(_build_semantic_indexes, limit=8)


def reference_name(value: str) -> str:
    return value.rsplit("/", 1)[-1]
