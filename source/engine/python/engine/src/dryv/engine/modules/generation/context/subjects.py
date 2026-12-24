from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from dryv.engine.contracts.generation.packs import (
    SelectionScope,
    SelectionSubject,
    selection_filter_classifiers,
)
from dryv.engine.modules.generation.context.models import (
    CollectorKind,
    ContextRootPath,
    ContextTypeRef,
    MetadataRootDefinition,
    SubjectContextDefinition,
)

_COLLECTED_SCOPES: tuple[SelectionScope, ...] = (
    "each",
    "all",
    "collects.scope",
    "collects.feature",
    "collects.group",
)
_SURFACE_SCOPES: tuple[SelectionScope, ...] = ("each", "all", "collects.group")
_DEFAULT_COLLECTORS: tuple[CollectorKind, ...] = ("group", "feature", "scope")
_SURFACE_COLLECTORS: tuple[CollectorKind, ...] = ("group",)


def _subject(
    subject: SelectionSubject,
    *,
    singular: tuple[str, ...],
    plural: tuple[str, ...],
    context_type: str,
    scopes: tuple[SelectionScope, ...] = _COLLECTED_SCOPES,
    collectors: tuple[CollectorKind, ...] = _DEFAULT_COLLECTORS,
) -> SubjectContextDefinition:
    return SubjectContextDefinition(
        subject=subject,
        singular_root=ContextRootPath(singular),
        plural_root=ContextRootPath(plural),
        allowed_scopes=scopes,
        collectors=collectors,
        filter_classifiers=selection_filter_classifiers(subject),
        context_type=ContextTypeRef(context_type),
    )


SUBJECT_CONTEXTS: tuple[SubjectContextDefinition, ...] = (
    _subject(
        "property.primitive",
        singular=("property", "primitive"),
        plural=("properties", "primitives"),
        context_type="primitive-property",
    ),
    _subject(
        "property.enum",
        singular=("property", "enum"),
        plural=("properties", "enums"),
        context_type="enum-property",
    ),
    _subject(
        "property.composite",
        singular=("property", "composite"),
        plural=("properties", "composites"),
        context_type="composite-property",
    ),
    _subject(
        "property.literal",
        singular=("property", "literal"),
        plural=("properties", "literals"),
        context_type="literal-property",
    ),
    _subject(
        "property.union",
        singular=("property", "union"),
        plural=("properties", "unions"),
        context_type="union-property",
    ),
    _subject(
        "property.record",
        singular=("property", "record"),
        plural=("properties", "records"),
        context_type="record-property",
    ),
    _subject(
        "property.tuple",
        singular=("property", "tuple"),
        plural=("properties", "tuples"),
        context_type="tuple-property",
    ),
    _subject(
        "property.generic",
        singular=("property", "generic"),
        plural=("properties", "generics"),
        context_type="generic-property",
    ),
    _subject(
        "property.temporal",
        singular=("property", "temporal"),
        plural=("properties", "temporal"),
        context_type="temporal-property",
    ),
    _subject("schema", singular=("schema",), plural=("schemas",), context_type="schema"),
    _subject(
        "expression",
        singular=("expression",),
        plural=("expressions",),
        context_type="expression",
    ),
    _subject("policy", singular=("policy",), plural=("policies",), context_type="policy"),
    _subject("failure", singular=("failure",), plural=("failures",), context_type="failure"),
    _subject("event", singular=("event",), plural=("events",), context_type="event"),
    _subject(
        "operation",
        singular=("operation",),
        plural=("operations",),
        context_type="operation",
    ),
    _subject("view", singular=("view",), plural=("views",), context_type="view"),
    _subject(
        "view.part",
        singular=("view", "part"),
        plural=("views", "parts"),
        context_type="view-part",
    ),
    _subject(
        "workflow",
        singular=("workflow",),
        plural=("workflows",),
        context_type="workflow",
    ),
    _subject(
        "surface",
        singular=("surface",),
        plural=("surfaces",),
        context_type="surface",
        scopes=_SURFACE_SCOPES,
        collectors=_SURFACE_COLLECTORS,
    ),
)

SUBJECT_CONTEXT_BY_SUBJECT: Mapping[SelectionSubject, SubjectContextDefinition] = MappingProxyType(
    {definition.subject: definition for definition in SUBJECT_CONTEXTS}
)

METADATA_ROOTS: tuple[MetadataRootDefinition, ...] = (
    MetadataRootDefinition(
        root=ContextRootPath(("migration",)),
        context_type=ContextTypeRef("migration"),
        availability=("global-demand",),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("application",)),
        context_type=ContextTypeRef("application"),
        availability=("all-invocations", "global-demand"),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("group",)),
        context_type=ContextTypeRef("group"),
        availability=("collects-group", "collects-feature", "collects-scope"),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("scope",)),
        context_type=ContextTypeRef("name"),
        availability=("collects-scope",),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("feature",)),
        context_type=ContextTypeRef("feature"),
        availability=("collects-feature",),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("pack",)),
        context_type=ContextTypeRef("pack"),
        availability=("all-invocations",),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("unit",)),
        context_type=ContextTypeRef("unit"),
        availability=("all-invocations",),
    ),
    MetadataRootDefinition(
        root=ContextRootPath(("file",)),
        context_type=ContextTypeRef("file"),
        availability=("rendered-file",),
    ),
)
