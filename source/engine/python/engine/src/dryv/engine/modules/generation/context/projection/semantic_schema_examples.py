"""Projection of `schema.example` and `schema.example_sources`."""

from __future__ import annotations

from collections.abc import Callable

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.context.models import ContextTypeRef
from dryv.engine.modules.semantic.examples import ExampleSource, derive_example_with_sources

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children
from .semantic_base import _object, project_canonical_value


def project_example_field(
    ir: DryvIR,
    schema_name: str,
    request: RequestedField,
    unsupported: Callable[[str, str], None],
) -> ProjectedField:
    derived = derive_example_with_sources(ir, schema_name)
    if request.name == "example":
        return ProjectedField(
            "example",
            ProjectedNull() if derived is None else project_canonical_value(derived.value),
        )
    return ProjectedField(
        "example_sources",
        ProjectedCollection(
            tuple(
                _project_source(source, request, unsupported)
                for source in (() if derived is None else derived.sources)
            )
        ),
    )


def _project_source(
    source: ExampleSource,
    request: RequestedField,
    unsupported: Callable[[str, str], None],
) -> ProjectedObject:
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("schema-example-source")):
        if child.name == "field":
            fields.append(
                ProjectedField(
                    "field",
                    ProjectedNull() if source.field is None else ProjectedScalar(source.field),
                )
            )
        elif child.name == "origin":
            fields.append(ProjectedField("origin", ProjectedScalar(source.origin)))
        elif child.name == "rule":
            fields.append(
                ProjectedField(
                    "rule",
                    ProjectedNull() if source.rule is None else ProjectedScalar(source.rule),
                )
            )
        else:
            unsupported("SchemaExampleSourceContext", child.name)
    return _object(fields)
