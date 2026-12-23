from __future__ import annotations

import re

from pydantic import BaseModel

from dryv.engine.contracts.generation.context.classification import (
    ArithmeticClassificationContext,
    ComparisonClassificationContext,
    HttpInputClassificationContext,
    HttpMethodClassificationContext,
    HttpPathSegmentClassificationContext,
    InvariantFormClassificationContext,
    OperandClassificationContext,
    PrimitiveClassificationContext,
    RelationClassificationContext,
    RelationLifecycleClassificationContext,
    RepresentationClassificationContext,
    SemanticValueClassificationContext,
    TemporalClassificationContext,
)
from dryv.engine.contracts.generation.context.common import (
    NameContext,
)
from dryv.engine.contracts.generation.context.metadata import (
    ApplicationContext,
    FeatureContext,
    FileContext,
    FileDependencyGroupsContext,
    FilePathContext,
    FileSourceContext,
    FileSymbolsContext,
    GeneratedArtifactPathContext,
    GeneratedArtifactReferenceContext,
    GeneratedDependencyContext,
    GeneratedRepresentationsContext,
    GroupContext,
    PackConnectionContext,
    PackContext,
    PackInputsContext,
    UnitContext,
    UnitDependenciesContext,
    UnitDependencyContext,
)
from dryv.engine.contracts.generation.context.migrations import (
    MigrationChangeContext,
    MigrationCheckContext,
    MigrationCheckLiteralContext,
    MigrationCheckTokenContext,
    MigrationColumnContext,
    MigrationCommentContext,
    MigrationContext,
    MigrationIndexTermContext,
    MigrationPredicateContext,
    MigrationViewColumnContext,
    MigrationViewContext,
)
from dryv.engine.contracts.generation.context.operation import (
    ScheduleContext,
)
from dryv.engine.contracts.generation.context.partitioning import (
    PartitionBoundContext,
    PartitionContext,
    PartitionLiteralContext,
    TablePartitionContext,
)
from dryv.engine.contracts.generation.context.types import (
    TypeContext,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef, ContextTypeRegistration

from .catalogue_models import (
    _SCHEDULE_VARIANTS,
    _TYPE_VARIANTS,
)
from .catalogue_models import (
    SEMANTIC_CONTEXT_MODELS as SEMANTIC_CONTEXT_MODELS,
)


def context_type_key(model: type[BaseModel]) -> str:
    name = model.__name__.removesuffix("Context")
    words = re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()
    return words


def _semantic(model: type[BaseModel]) -> ContextTypeRegistration:
    if model in {
        ArithmeticClassificationContext,
        ComparisonClassificationContext,
        HttpInputClassificationContext,
        HttpMethodClassificationContext,
        HttpPathSegmentClassificationContext,
        InvariantFormClassificationContext,
        OperandClassificationContext,
        SemanticValueClassificationContext,
        PrimitiveClassificationContext,
        RelationClassificationContext,
        RelationLifecycleClassificationContext,
        RepresentationClassificationContext,
        TemporalClassificationContext,
    }:
        return ContextTypeRegistration(
            model=model,
            key=context_type_key(model),
            source="derived",
            provider="derived",
        )
    return ContextTypeRegistration(model=model, key=context_type_key(model))


CONTEXT_TYPE_REGISTRATIONS: tuple[ContextTypeRegistration, ...] = (
    *tuple(
        _semantic(model)
        for model in (
            MigrationContext,
            MigrationChangeContext,
            MigrationCheckContext,
            MigrationCheckTokenContext,
            MigrationCheckLiteralContext,
            MigrationCommentContext,
            MigrationColumnContext,
            MigrationIndexTermContext,
            MigrationPredicateContext,
            MigrationViewColumnContext,
            MigrationViewContext,
            PackConnectionContext,
            PartitionLiteralContext,
            PartitionBoundContext,
            PartitionContext,
            TablePartitionContext,
        )
    ),
    ContextTypeRegistration(
        model=NameContext,
        key=context_type_key(NameContext),
        source="derived",
        provider="naming",
    ),
    *tuple(_semantic(model) for model in SEMANTIC_CONTEXT_MODELS),
    ContextTypeRegistration(
        model=TypeContext,
        key=context_type_key(TypeContext),
        kind="recursive-root",
        variants=tuple(ContextTypeRef(context_type_key(model)) for model in _TYPE_VARIANTS),
    ),
    *tuple(_semantic(model) for model in _TYPE_VARIANTS),
    ContextTypeRegistration(
        model=ApplicationContext,
        key=context_type_key(ApplicationContext),
        source="runtime-ir",
        provider="application",
    ),
    ContextTypeRegistration(
        model=GroupContext,
        key=context_type_key(GroupContext),
        source="mixed",
        provider="ownership",
    ),
    ContextTypeRegistration(
        model=FeatureContext,
        key=context_type_key(FeatureContext),
        source="mixed",
        provider="ownership",
    ),
    ContextTypeRegistration(
        model=ScheduleContext,
        key=context_type_key(ScheduleContext),
        kind="variant-root",
        variants=tuple(ContextTypeRef(context_type_key(model)) for model in _SCHEDULE_VARIANTS),
    ),
    ContextTypeRegistration(
        model=PackInputsContext,
        key=context_type_key(PackInputsContext),
        kind="named-map",
        source="pack-configuration",
        provider="pack-input",
        named_map_key_policy="pack-input-declaration",
    ),
    ContextTypeRegistration(
        model=PackContext,
        key=context_type_key(PackContext),
        source="pack-configuration",
        provider="pack-input",
    ),
    ContextTypeRegistration(
        model=FileSymbolsContext,
        key=context_type_key(FileSymbolsContext),
        kind="named-map",
        source="planning",
        provider="planning-file",
        named_map_key_policy="planned-symbol-declaration",
    ),
    *tuple(
        ContextTypeRegistration(
            model=model,
            key=context_type_key(model),
            source="planning",
            provider="planning-file",
        )
        for model in (
            FileSourceContext,
            FilePathContext,
            GeneratedArtifactPathContext,
            GeneratedArtifactReferenceContext,
            GeneratedDependencyContext,
            GeneratedRepresentationsContext,
            FileDependencyGroupsContext,
            FileContext,
            UnitDependencyContext,
            UnitDependenciesContext,
            UnitContext,
        )
    ),
)
