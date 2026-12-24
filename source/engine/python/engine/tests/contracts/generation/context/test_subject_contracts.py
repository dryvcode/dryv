from __future__ import annotations

from typing import get_args, get_origin

from dryv.engine.contracts.generation.context import (
    ApplicationContext,
    EventContext,
    FailureContext,
    FeatureContext,
    GroupContext,
    OperationContext,
    OperationFacetsContext,
    OperationPortLinkContext,
    SchemaContext,
    SchemaFacetsContext,
    SchemaFieldContext,
    SchemaStorageContext,
    SemanticValueContext,
    TypeContext,
    ValuePortContext,
    ViewContext,
    ViewPartContext,
    WorkflowContext,
    WorkflowPortLinkContext,
)


def _contains(annotation: object, expected: type[object]) -> bool:
    return annotation is expected or expected in get_args(annotation)


def test_schema_field_reuses_semantic_value_context() -> None:
    assert SchemaFieldContext.model_fields["value"].annotation is SemanticValueContext


def test_schema_storage_is_optional_singular_not_collection() -> None:
    annotation = SchemaFacetsContext.model_fields["storage"].annotation

    assert _contains(annotation, SchemaStorageContext)
    assert get_origin(annotation) is not list


def test_operation_facets_are_optional_singular_objects() -> None:
    for field_name in ("http", "websocket", "rpc", "schedule"):
        annotation = OperationFacetsContext.model_fields[field_name].annotation
        assert get_origin(annotation) is not list
        assert type(None) in get_args(annotation)


def test_operation_input_and_output_are_singular_and_workflows_keep_ports() -> None:
    for field_name in ("input", "output"):
        annotation = OperationContext.model_fields[field_name].annotation
        assert get_origin(annotation) is not list
        assert type(None) in get_args(annotation)
    workflow_inputs = WorkflowContext.model_fields["inputs"].annotation
    assert get_args(workflow_inputs) == (ValuePortContext,)


def test_event_payload_reuses_semantic_value_context() -> None:
    annotation = EventContext.model_fields["payload"].annotation

    assert _contains(annotation, SemanticValueContext)


def test_failure_payload_remains_type_context() -> None:
    annotation = FailureContext.model_fields["payload"].annotation

    assert _contains(annotation, TypeContext)
    assert not _contains(annotation, SemanticValueContext)


def test_view_parts_reuse_exact_view_part_context() -> None:
    annotation = ViewContext.model_fields["parts"].annotation

    assert get_args(annotation) == (ViewPartContext,)


def test_structural_metadata_stays_bounded() -> None:
    assert set(ApplicationContext.model_fields) == {
        "stores",
        "provides",
        "consumes",
        "relays",
        "id",
        "name",
        "description",
        "tags",
        "roles",
        "notes",
        "group",
        "facets",
        "theme",
        "destinations",
        "transitions",
    }
    assert set(GroupContext.model_fields) == {
        "id",
        "name",
        "description",
        "tags",
        "roles",
        "notes",
        "parent",
        "extends",
        "lineage",
        "facets",
    }
    assert set(FeatureContext.model_fields) == {
        "module_scope",
        "id",
        "name",
        "description",
        "tags",
        "roles",
        "notes",
        "group",
        "extends",
        "lineage",
    }


def test_schema_feature_is_singular_canonical_ownership() -> None:
    annotation = SchemaContext.model_fields["feature"].annotation

    assert get_origin(annotation) is not list


def test_operation_and_workflow_port_links_reuse_semantic_value_context() -> None:
    assert OperationPortLinkContext.model_fields["value"].annotation is SemanticValueContext
    assert WorkflowPortLinkContext.model_fields["value"].annotation is SemanticValueContext
