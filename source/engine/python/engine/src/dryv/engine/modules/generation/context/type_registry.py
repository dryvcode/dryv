from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType, UnionType
from typing import get_args, get_origin

from pydantic import BaseModel

from dryv.engine.contracts.generation.context import (
    ArrayBoundsContext,
    CompositeFieldContext,
    DefaultValueContext,
    EnumPropertyContext,
    EnumValueContext,
    EventContext,
    FailureContext,
    FileContext,
    FileDependencyGroupsContext,
    FilePathContext,
    GeneratedArtifactPathContext,
    GeneratedArtifactReferenceContext,
    GeneratedDependencyContext,
    GeneratedRepresentationsContext,
    GenericPropertyContext,
    HttpFacetContext,
    HttpInputBindingContext,
    HttpPathContext,
    HttpPathSegmentContext,
    InputFieldContext,
    InvariantComparisonContext,
    InvariantFormContext,
    InvariantOperandContext,
    InvariantTermContext,
    LengthContext,
    NameContext,
    OperationContext,
    OperationInputContext,
    OperationOutputContext,
    OperationPortLinkContext,
    OperationScopeContext,
    OperationScopeSourceContext,
    PatternContext,
    PrimitiveConstraintsContext,
    PrimitivePropertyContext,
    PropertySemanticValueContext,
    RangeContext,
    RelationContext,
    RepresentationContext,
    SchemaContext,
    SchemaFieldContext,
    SchemaFieldLinkContext,
    SchemaInvariantContext,
    SemanticValueContext,
    SurfaceContext,
    TemporalPropertyContext,
    TuplePropertyContext,
    UnionPropertyContext,
    ValuePortContext,
    ViewContext,
    WorkflowContext,
    WorkflowPortLinkContext,
)
from dryv.engine.modules.generation.context.catalogue import CONTEXT_TYPE_REGISTRATIONS
from dryv.engine.modules.generation.context.models import (
    CollectionOrdering,
    CompositionKind,
    ContextCardinality,
    ContextFieldDefinition,
    ContextFieldPolicy,
    ContextProviderId,
    ContextSourceClass,
    ContextTypeDefinition,
    ContextTypeRef,
    ReferenceBoundary,
)

_REGISTRATION_BY_MODEL = MappingProxyType(
    {registration.model: registration for registration in CONTEXT_TYPE_REGISTRATIONS}
)
_REF_BY_MODEL = MappingProxyType(
    {
        registration.model: ContextTypeRef(registration.key)
        for registration in CONTEXT_TYPE_REGISTRATIONS
    }
)

_BORROWED_FIELDS = frozenset(
    {
        (CompositeFieldContext, "value"),
        (SchemaFieldContext, "value"),
        (SchemaContext, "extends"),
        (SemanticValueContext, "property"),
        (SemanticValueContext, "schema_"),
        (EventContext, "payload"),
        (FailureContext, "payload"),
        (ValuePortContext, "value"),
        (OperationPortLinkContext, "value"),
        (InputFieldContext, "value"),
        (OperationInputContext, "value"),
        (OperationOutputContext, "value"),
        (OperationScopeSourceContext, "value"),
        (WorkflowPortLinkContext, "value"),
        (ViewContext, "parts"),
        *{
            (PropertySemanticValueContext, field)
            for field in (
                "primitive",
                "enum",
                "composite",
                "literal",
                "union",
                "record",
                "tuple",
                "generic",
                "temporal",
            )
        },
    }
)

_DECLARED_ORDER_FIELDS = frozenset(
    {
        (EnumPropertyContext, "values"),
        (TuplePropertyContext, "items"),
        (UnionPropertyContext, "members"),
        (GenericPropertyContext, "parameters"),
        (GenericPropertyContext, "arguments"),
        (OperationContext, "inputs"),
        (OperationContext, "outputs"),
        (OperationScopeContext, "bindings"),
        (OperationScopeContext, "client_fields"),
        (HttpFacetContext, "inputs"),
        (HttpFacetContext, "outputs"),
        (HttpFacetContext, "failures"),
        (HttpFacetContext, "auth"),
        (HttpFacetContext, "clear"),
        (WorkflowContext, "inputs"),
        (WorkflowContext, "outputs"),
        (WorkflowContext, "steps"),
        (WorkflowContext, "transitions"),
        (WorkflowContext, "output_bindings"),
    }
)

_PLANNER_ORDER_FIELDS = frozenset(
    {
        (FileContext, "dependencies"),
        (FileContext, "exports"),
        (GeneratedArtifactReferenceContext, "subjects"),
    }
)

_PLANNING_FIELDS: frozenset[tuple[type[BaseModel], str]] = frozenset(
    {
        (SemanticValueContext, "generated"),
        (SchemaFieldLinkContext, "generated"),
        (FileContext, "dependency_groups"),
        (GeneratedDependencyContext, "is_self"),
    }
)
_GROUPED_REPRESENTATIONS = (
    "same_pack",
    "schema_types",
    "schema_validation",
    "schema_persistence",
    "schema_examples",
    "property_enum_types",
    "property_types",
    "operation_client",
    "operation_server",
    "operation_implementation",
    "operation_usecase",
    "module_provider",
)

_FIELD_POLICIES: Mapping[tuple[type[BaseModel], str], ContextFieldPolicy] = MappingProxyType(
    {
        **{
            key: ContextFieldPolicy(field=key[1], source="planning", provider="planning-file")
            for key in _PLANNING_FIELDS
        },
        **{
            (model, field): ContextFieldPolicy(
                field=field, ordering="planner", source="planning", provider="planning-file"
            )
            for model, fields in (
                (GeneratedRepresentationsContext, ("all", "same_pack")),
                (FileDependencyGroupsContext, _GROUPED_REPRESENTATIONS),
            )
            for field in fields
        },
        **{
            key: ContextFieldPolicy(field=key[1], source="derived", provider="derived")
            for key in frozenset[tuple[type[BaseModel], str]](
                {
                    (HttpPathContext, "resolved"),
                    (HttpPathSegmentContext, "is_"),
                    (FilePathContext, "directory"),
                    (FilePathContext, "name"),
                    (GeneratedArtifactPathContext, "relative"),
                    (GeneratedArtifactPathContext, "import_root"),
                    (GeneratedArtifactPathContext, "prefixed"),
                    (SurfaceContext, "views"),
                    (SurfaceContext, "applications"),
                    (SemanticValueContext, "is_"),
                    (PrimitivePropertyContext, "is_"),
                    (TemporalPropertyContext, "is_"),
                    (HttpFacetContext, "is_"),
                    (HttpInputBindingContext, "is_"),
                    (RepresentationContext, "is_"),
                    (RelationContext, "is_"),
                    (RelationContext, "on_delete_is"),
                    (RelationContext, "on_update_is"),
                    (InvariantFormContext, "is_"),
                    (InvariantComparisonContext, "is_"),
                    (InvariantOperandContext, "is_"),
                    (InvariantOperandContext, "operator_is"),
                    *{(LengthContext, field) for field in ("has_exact", "has_min", "has_max")},
                    *{(RangeContext, field) for field in ("has_min", "has_max")},
                    *{(ArrayBoundsContext, field) for field in ("has_min", "has_max")},
                    *{
                        (PatternContext, field)
                        for field in (
                            "match_json",
                            "starts_json",
                            "ends_json",
                            "allow_json",
                            "deny_json",
                        )
                    },
                    (DefaultValueContext, "value_json"),
                    (EnumValueContext, "value_json"),
                    (SchemaInvariantContext, "message_json"),
                    (InvariantOperandContext, "value_json"),
                    (InvariantTermContext, "value_json"),
                    *{
                        (PrimitiveConstraintsContext, field)
                        for field in (
                            "has_multiple_of",
                            "has_bits",
                            "has_unsigned",
                            "has_precision",
                            "has_scale",
                        )
                    },
                }
            )
        },
    }
)


def _target_refs(annotation: object) -> tuple[ContextTypeRef, ...]:
    found: list[ContextTypeRef] = []

    def visit(value: object) -> None:
        if isinstance(value, type) and issubclass(value, BaseModel):
            reference = _REF_BY_MODEL.get(value)
            if reference is not None and reference not in found:
                found.append(reference)
            return
        for argument in get_args(value):
            if argument is not type(None):
                visit(argument)

    visit(annotation)
    return tuple(found)


def _cardinality(
    annotation: object,
    targets: tuple[ContextTypeRef, ...],
) -> ContextCardinality:
    origin = get_origin(annotation)
    if origin is list:
        return "collection"
    if origin is dict:
        return "named-map"
    if targets:
        target_kinds = {
            _REGISTRATION_BY_MODEL[model].kind
            for model, reference in _REF_BY_MODEL.items()
            if reference in targets
        }
        if "named-map" in target_kinds:
            return "named-map"
    if origin is UnionType and type(None) in get_args(annotation):
        return "optional"
    if type(None) in get_args(annotation):
        return "optional"
    return "one"


def _ordering(
    model: type[BaseModel],
    field_name: str,
    cardinality: ContextCardinality,
    source: ContextSourceClass,
) -> CollectionOrdering:
    if cardinality not in {"collection", "named-map"}:
        return "none"
    if (model, field_name) in _PLANNER_ORDER_FIELDS:
        return "planner"
    if (model, field_name) in _DECLARED_ORDER_FIELDS:
        return "declared"
    if source == "planning":
        return "planner"
    return "canonical"


def _source_and_provider(
    model: type[BaseModel],
    field_name: str,
    targets: tuple[ContextTypeRef, ...],
    default_source: ContextSourceClass,
    default_provider: ContextProviderId,
) -> tuple[ContextSourceClass, ContextProviderId]:
    name_ref = _REF_BY_MODEL.get(NameContext)
    if name_ref is not None and name_ref in targets:
        return "derived", "naming"
    if field_name in {"group", "feature", "parent"} and any(
        target.key == "semantic-link" for target in targets
    ):
        return "derived", "ownership"
    policy = _FIELD_POLICIES.get((model, field_name))
    if policy is not None:
        return policy.source or default_source, policy.provider or default_provider
    return default_source, default_provider


def _composition(
    model: type[BaseModel],
    field_name: str,
    targets: tuple[ContextTypeRef, ...],
) -> tuple[CompositionKind, ReferenceBoundary]:
    if any(target.key == "semantic-link" for target in targets):
        return "reference", "bounded-link"
    if (model, field_name) in _BORROWED_FIELDS:
        return "borrowed", "full-context"
    return "local", "none"


def _fields(registration_model: type[BaseModel]) -> tuple[ContextFieldDefinition, ...]:
    registration = _REGISTRATION_BY_MODEL[registration_model]
    if registration.kind != "object":
        return ()

    fields: list[ContextFieldDefinition] = []
    for internal_name, field in registration_model.model_fields.items():
        annotation = field.annotation
        targets = _target_refs(annotation)
        cardinality = _cardinality(annotation, targets)
        source, provider = _source_and_provider(
            registration_model,
            internal_name,
            targets,
            registration.source,
            registration.provider,
        )
        composition, reference_boundary = _composition(
            registration_model,
            internal_name,
            targets,
        )
        fields.append(
            ContextFieldDefinition(
                name=field.serialization_alias or field.alias or internal_name,
                cardinality=cardinality,
                required=field.is_required(),
                ordering=_ordering(
                    registration_model,
                    internal_name,
                    cardinality,
                    source,
                ),
                source=source,
                composition=composition,
                reference_boundary=reference_boundary,
                targets=targets,
                provider=provider,
            )
        )
    return tuple(fields)


def build_context_type_registry() -> tuple[ContextTypeDefinition, ...]:
    definitions = tuple(
        ContextTypeDefinition(
            key=registration.key,
            model=registration.model,
            kind=registration.kind,
            fields=_fields(registration.model),
            source=registration.source,
            provider=registration.provider,
            named_map_key_policy=registration.named_map_key_policy,
            variants=registration.variants,
        )
        for registration in CONTEXT_TYPE_REGISTRATIONS
    )

    keys = [definition.key for definition in definitions]
    if len(keys) != len(set(keys)):
        raise RuntimeError("context type registry contains duplicate keys")

    return tuple(sorted(definitions, key=lambda definition: definition.key))


CONTEXT_TYPES = build_context_type_registry()
CONTEXT_TYPE_BY_KEY: Mapping[str, ContextTypeDefinition] = MappingProxyType(
    {definition.key: definition for definition in CONTEXT_TYPES}
)
