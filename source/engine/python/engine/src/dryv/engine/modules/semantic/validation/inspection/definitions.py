from __future__ import annotations

from dryv.engine.contracts.semantic import (
    Dependency,
    DryvIR,
    EventOperationListener,
    GenericApplicationExpression,
    GenericApplicationProperty,
    GenericDefinitionProperty,
    OperationPortRef,
    ProjectionLineage,
    RecordTypeExpression,
    SchemaFieldRef,
    SourceFieldInput,
    TupleTypeExpression,
    TypeExpression,
)

from .dependencies import _append_refs
from .types import _add_type_dependencies


def _field_target(ref: SchemaFieldRef) -> str:
    return f"{ref.ref}::{ref.field}"


def _port_target(ref: object) -> str:
    target = getattr(ref, "ref", "")
    direction = getattr(ref, "direction", "")
    if isinstance(ref, OperationPortRef):
        # Operations: the output, the whole input, or one named input field.
        return f"{target}::{direction}" + (f".{ref.field}" if ref.field else "")
    index = getattr(ref, "index", -1)
    return f"{target}::{direction}[{index}]"


def _inspect_property_dependencies(ir: DryvIR, dependencies: list[Dependency]) -> None:
    registries = (
        ("primitives", ir.properties.primitives),
        ("enums", ir.properties.enums),
        ("composites", ir.properties.composites),
        ("literals", ir.properties.literals),
        ("unions", ir.properties.unions),
        ("records", ir.properties.records),
        ("tuples", ir.properties.tuples),
        ("generics", ir.properties.generics),
        ("temporal", ir.properties.temporal),
    )
    for registry_name, registry in registries:
        for name, definition in registry.items():
            deprecated = getattr(definition, "deprecated", None)
            if deprecated is not None and deprecated.replaced_by is not None:
                dependencies.append(
                    Dependency(
                        source=f"#/properties/{registry_name}/{name}/deprecated/replaced_by",
                        target=deprecated.replaced_by.ref,
                        reason="type",
                    )
                )

    for name, composite in ir.properties.composites.items():
        for field_name, composite_field in composite.fields.items():
            if composite_field.ref is not None:
                dependencies.append(
                    Dependency(
                        source=f"#/properties/composites/{name}/fields/{field_name}",
                        target=composite_field.ref,
                        reason="type",
                    )
                )

    for name, union in ir.properties.unions.items():
        for member_name, member in union.members.items():
            _add_type_dependencies(
                dependencies,
                f"#/properties/unions/{name}/members/{member_name}",
                member,
            )

    for name, record in ir.properties.records.items():
        _add_type_dependencies(
            dependencies,
            f"#/properties/records/{name}",
            TypeExpression(root=RecordTypeExpression(keys=record.keys, values=record.values)),
        )

    for name, tuple_property in ir.properties.tuples.items():
        _add_type_dependencies(
            dependencies,
            f"#/properties/tuples/{name}",
            TypeExpression(root=TupleTypeExpression(items=tuple_property.items)),
        )

    for name, generic in ir.properties.generics.items():
        if isinstance(generic, GenericDefinitionProperty):
            _add_type_dependencies(
                dependencies,
                f"#/properties/generics/{name}/value",
                generic.value,
            )
        elif isinstance(generic, GenericApplicationProperty):
            _add_type_dependencies(
                dependencies,
                f"#/properties/generics/{name}",
                TypeExpression(
                    root=GenericApplicationExpression(
                        target=generic.target,
                        arguments=generic.arguments,
                    )
                ),
            )

    for name, temporal in ir.properties.temporal.items():
        if temporal.point is not None:
            dependencies.append(
                Dependency(
                    source=f"#/properties/temporal/{name}/point",
                    target=temporal.point.ref,
                    reason="type",
                )
            )


def _inspect_schema_fields(ir: DryvIR, schema_name: str, dependencies: list[Dependency]) -> None:
    schema = ir.schemas[schema_name]
    schema_ref = f"#/schemas/{schema_name}"
    for field_name, field in schema.fields.items():
        field_path = f"{schema_ref}/fields/{field_name}"
        if field.ref is not None:
            dependencies.append(Dependency(source=field_path, target=field.ref, reason="type"))
        if field.generated is not None:
            dependencies.append(
                Dependency(
                    source=f"{field_path}/generated",
                    target=field.generated.expression.ref,
                    reason="source",
                )
            )
        if field.policy is not None:
            for policy_ref in (field.policy.read, field.policy.write):
                if policy_ref is not None:
                    dependencies.append(
                        Dependency(source=field_path, target=policy_ref.ref, reason="policy")
                    )
        if field.relation is not None:
            dependencies.append(
                Dependency(
                    source=f"{field_path}/relation/target",
                    target=_field_target(field.relation.target),
                    reason="binding",
                )
            )
        if field.related is not None:
            dependencies.append(
                Dependency(
                    source=f"{field_path}/related/via",
                    target=_field_target(field.related.via),
                    reason="binding",
                )
            )
            if field.related.inverse is not None:
                dependencies.append(
                    Dependency(
                        source=f"{field_path}/related/inverse",
                        target=_field_target(field.related.inverse),
                        reason="binding",
                    )
                )
        for source_name, source in (field.sources or {}).items():
            source_path = f"{field_path}/sources/{source_name}"
            dependencies.append(
                Dependency(
                    source=f"{source_path}/output",
                    target=_port_target(source.output),
                    reason="operation",
                )
            )
            for source_input_index, binding in enumerate(source.inputs or []):
                dependencies.append(
                    Dependency(
                        source=f"{source_path}/inputs/{source_input_index}/target",
                        target=_port_target(binding.target),
                        reason="binding",
                    )
                )
                if isinstance(binding.source, SourceFieldInput):
                    dependencies.append(
                        Dependency(
                            source=f"{source_path}/inputs/{source_input_index}/source",
                            target=_field_target(binding.source.value),
                            reason="binding",
                        )
                    )


def _inspect_definitions(
    ir: DryvIR,
    dependencies: list[Dependency],
    lineage: list[ProjectionLineage],
) -> None:
    _inspect_property_dependencies(ir, dependencies)

    for schema_name, schema in ir.schemas.items():
        schema_ref = f"#/schemas/{schema_name}"
        if schema.extends is not None:
            dependencies.append(
                Dependency(source=schema_ref, target=schema.extends.ref, reason="extends")
            )
        if schema.projection is not None:
            dependencies.append(
                Dependency(
                    source=schema_ref,
                    target=schema.projection.source.ref,
                    reason="projection",
                )
            )
            for output_name, mapping in schema.projection.fields.items():
                source = f"{schema.projection.source.ref}::{mapping.source_field}"
                lineage.append(
                    ProjectionLineage(
                        field=f"{schema_ref}::{output_name}",
                        source=source,
                    )
                )
                dependencies.append(
                    Dependency(
                        source=f"{schema_ref}/projection/fields/{output_name}",
                        target=source,
                        reason="lineage",
                    )
                )
            _append_refs(
                dependencies,
                f"{schema_ref}/projection",
                schema.projection.policies or [],
                "policy",
            )

        _inspect_schema_fields(ir, schema_name, dependencies)
        for view_name, view in (schema.views or {}).items():
            dependencies.append(
                Dependency(
                    source=f"{schema_ref}/views/{view_name}",
                    target=view.query.ref,
                    reason="source",
                )
            )

        storage = None if schema.facets is None else schema.facets.storage
        if storage is not None:
            storage_path = f"{schema_ref}/facets/storage"
            for field_name in storage.primary_key or []:
                dependencies.append(
                    Dependency(
                        source=f"{storage_path}/primary_key",
                        target=f"{schema_ref}::{field_name}",
                        reason="storage",
                    )
                )
            for storage_index_position, storage_index in enumerate(storage.indexes or []):
                for field_name in storage_index.fields:
                    dependencies.append(
                        Dependency(
                            source=f"{storage_path}/indexes/{storage_index_position}",
                            target=f"{schema_ref}::{field_name}",
                            reason="storage",
                        )
                    )

    for name, failure in ir.failures.items():
        if failure.payload is not None:
            _add_type_dependencies(dependencies, f"#/failures/{name}/payload", failure.payload)

    for name, event in ir.events.items():
        event_ref = f"#/events/{name}"
        if event.payload is not None:
            dependencies.append(
                Dependency(source=f"{event_ref}/payload", target=event.payload.ref, reason="type")
            )
        if event.live is not None:
            _append_refs(dependencies, event_ref, event.live.access().policy_refs(), "policy")
        for listener in event.listeners:
            target = (
                listener.operation.ref
                if isinstance(listener, EventOperationListener)
                else listener.workflow.ref
            )
            dependencies.append(
                Dependency(source=f"{event_ref}/listeners", target=target, reason="listener")
            )

    for operation_name, operation in ir.operations.items():
        operation_ref = f"#/operations/{operation_name}"
        for port_path, value in operation.value_refs():
            dependencies.append(
                Dependency(source=f"{operation_ref}/{port_path}", target=value.ref, reason="type")
            )
        _append_refs(dependencies, operation_ref, operation.failures, "failure")
        _append_refs(dependencies, operation_ref, operation.emits, "event")
        _append_refs(dependencies, operation_ref, operation.access.policy_refs(), "policy")
        _append_refs(
            dependencies,
            operation_ref,
            operation.execution.invalidates,
            "operation",
        )
        for index, port in enumerate(operation.execution.approval or ()):
            dependencies.append(
                Dependency(
                    source=f"{operation_ref}/execution/approval/{index}",
                    target=_port_target(port),
                    reason="binding",
                )
            )
        if (
            operation.execution.idempotency is not None
            and operation.execution.idempotency.key != "client"
        ):
            dependencies.append(
                Dependency(
                    source=f"{operation_ref}/execution/idempotency/key",
                    target=_port_target(operation.execution.idempotency.key),
                    reason="binding",
                )
            )
