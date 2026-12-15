from __future__ import annotations

from dryv.engine.contracts.generation.migrations import (
    ColumnSnapshot,
    ForeignKeySnapshot,
    IndexSnapshot,
    NullPredicateSnapshot,
    StorageComment,
    StorageSnapshot,
    TableSnapshot,
    ViewColumnSnapshot,
    ViewSnapshot,
)
from dryv.engine.contracts.generation.migrations.checks import CheckNode, CheckSnapshot
from dryv.engine.contracts.semantic import BooleanProperty, DryvIR, NumberProperty, StringProperty
from dryv.engine.contracts.semantic.foundation.common import CanonicalValue
from dryv.engine.modules.semantic.invariant_forms import null_condition, spatial_calculation
from dryv.engine.modules.semantic.schemas import (
    soft_delete_marker,
    effective_fields,
    effective_invariants,
    effective_storage_namespace,
    effective_storage_store,
)
from dryv.engine.modules.semantic.storage_partitioning import PartitionColumn
from dryv.engine.modules.semantic.storage_views import storage_view
from dryv.engine.modules.semantic.validation import validate_runtime_ir
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    composite_enforces_relation,
    effective_primary_key,
    effective_storage_constraints,
    effective_storage_indexes,
    store_partitioning,
)

from .checks import check_rule, literal, normalize_rule
from .snapshot_names import constraint_name as constraint_name
from .snapshot_names import content_digest as content_digest
from .snapshot_references import composite_references


def storage_snapshot(ir: DryvIR, store: str) -> StorageSnapshot:
    validation = validate_runtime_ir(ir)
    if not validation.valid:
        raise ValueError(
            "invalid migration target: "
            + "; ".join(f"{item.code}: {item.message}" for item in validation.diagnostics)
        )
    if store not in ir.stores:
        raise ValueError(f"undefined logical store {store}")
    comments = [
        StorageComment(kind="namespace", namespace=namespace, description=description)
        for namespace, description in sorted(ir.stores[store].namespace_descriptions.items())
    ]
    tables = []
    views: list[ViewSnapshot] = []
    extensions = set(ir.stores[store].extensions or [])
    unsupported = []
    for name, schema in sorted(ir.schemas.items()):
        if (
            schema.abstract
            or schema.facets is None
            or schema.facets.storage is None
            or effective_storage_store(ir, name) != store
        ):
            continue
        storage = schema.facets.storage
        namespace = effective_storage_namespace(ir, name)
        if namespace is None or storage.name is None:
            unsupported.append(
                f"{name}: migrations require explicit storage namespace and table name"
            )
            continue
        if namespace == "_dryv":
            unsupported.append(f"{name}: _dryv is reserved for migration bookkeeping")
        if schema.description is not None:
            comments.append(
                StorageComment(
                    kind="table",
                    namespace=namespace,
                    table=storage.name,
                    description=schema.description,
                )
            )
        checks: list[CheckSnapshot] = []
        columns = []
        foreign_keys = []
        for field_name, field in effective_fields(ir, name):
            primitive = (
                None
                if field.ref is None
                else ir.properties.primitives.get(
                    field.ref.removeprefix("#/properties/primitives/")
                )
            )
            kind = "text"
            if field.array is not None or (field.ref is None and field.geometry is None):
                unsupported.append(
                    f"{name}.{field_name}: supply a reviewed storage mapping for non-scalar fields"
                )
                continue
            if field.geometry is not None and field.geometry.geography:
                unsupported.append(
                    f"{name}.{field_name}: geography storage requires a reviewed PostgreSQL mapping"
                )
                continue
            if field.geometry is not None:
                kind = "geometry"
                extensions.add("postgis")
            elif isinstance(primitive, StringProperty):
                kind = "uuid" if primitive.format == "uuid" else "text"
                if primitive.length is not None or primitive.pattern is not None:
                    unsupported.append(
                        f"{name}.{field_name}: string length/pattern constraints require a reviewed PostgreSQL mapping"
                    )
            elif (
                isinstance(primitive, NumberProperty)
                and primitive.kind == "double"
                and primitive.range is None
                and primitive.multiple_of is None
            ):
                kind = "double precision"
            elif isinstance(primitive, NumberProperty):
                kind = (
                    "bigint"
                    if primitive.kind == "integer" and primitive.bits == 64
                    else "integer"
                    if primitive.kind == "integer"
                    else "numeric"
                )
                if (
                    primitive.kind != "integer"
                    or primitive.bits not in {None, 32, 64}
                    or primitive.unsigned
                    or primitive.range is not None
                    or primitive.multiple_of is not None
                ):
                    unsupported.append(
                        f"{name}.{field_name}: numeric precision, range, unsigned or multiple constraints require a reviewed PostgreSQL mapping"
                    )
            elif isinstance(primitive, BooleanProperty):
                kind = "boolean"
            elif field.ref is not None and field.ref.startswith("#/properties/enums/"):
                enum = ir.properties.enums[field.ref.removeprefix("#/properties/enums/")]
                values = [member.value for member in enum.values.values()]
                integers = [
                    value
                    for value in values
                    if isinstance(value, int) and not isinstance(value, bool)
                ]
                if all(isinstance(value, bool) for value in values):
                    kind = "boolean"
                elif all(isinstance(value, str) for value in values):
                    kind = "text"
                elif all(
                    isinstance(value, int) and not isinstance(value, bool) for value in values
                ):
                    kind = (
                        "integer"
                        if all(-(2**31) <= value < 2**31 for value in integers)
                        else "bigint"
                        if all(-(2**63) <= value < 2**63 for value in integers)
                        else "numeric"
                    )
                elif all(
                    isinstance(value, (int, float)) and not isinstance(value, bool)
                    for value in values
                ):
                    kind = "double precision"
                else:
                    unsupported.append(
                        f"{name}.{field_name}: enum SQL mapping requires homogeneous scalar members"
                    )
                    continue
            elif field.ref is not None and field.ref.startswith("#/properties/temporal/"):
                temporal = ir.properties.temporal[field.ref.removeprefix("#/properties/temporal/")]
                if (
                    temporal.kind not in {"date", "date-time", "instant"}
                    or temporal.range
                    or temporal.past
                    or temporal.future
                ):
                    unsupported.append(
                        f"{name}.{field_name}: temporal constraints require a reviewed PostgreSQL mapping"
                    )
                    continue
                kind = {"date": "date", "date-time": "timestamp", "instant": "timestamptz"}[
                    temporal.kind
                ]
            else:
                unsupported.append(
                    f"{name}.{field_name}: PostgreSQL migration mapping is not available for this property; provide a reviewed mapping before migration"
                )
                continue
            description = field.description
            if description is None:
                if primitive is not None:
                    description = primitive.description
                elif field.ref is not None and field.ref.startswith("#/properties/temporal/"):
                    description = ir.properties.temporal[
                        field.ref.removeprefix("#/properties/temporal/")
                    ].description
            if description is not None:
                comments.append(
                    StorageComment(
                        kind="column",
                        namespace=namespace,
                        table=storage.name,
                        name=field_name,
                        description=description,
                    )
                )
            if field.ref is not None and field.ref.startswith("#/properties/enums/"):
                enum = ir.properties.enums[field.ref.removeprefix("#/properties/enums/")]
                alternatives = [
                    CheckNode(
                        kind="operation",
                        operator="equal",
                        children=[
                            CheckNode(kind="field", field=field_name),
                            literal(CanonicalValue(root=member.value)),
                        ],
                    )
                    for _, member in sorted(enum.values.items())
                ]
                if field.nullable or field.optional:
                    alternatives.append(
                        CheckNode(
                            kind="operation",
                            operator="equal",
                            children=[CheckNode(kind="field", field=field_name), literal(None)],
                        )
                    )
                rule = (
                    alternatives[0]
                    if len(alternatives) == 1
                    else CheckNode(kind="operation", operator="or", children=alternatives)
                )
                checks.append(
                    CheckSnapshot(
                        name=constraint_name("enum", f"{name}.{field_name}"),
                        rule=normalize_rule(rule),
                    )
                )
            if (
                field.ref is not None
                and field.ref.startswith("#/properties/enums/")
                and field.description is None
            ):
                enum_description = ir.properties.enums[
                    field.ref.removeprefix("#/properties/enums/")
                ].description
                if enum_description is not None:
                    comments.append(
                        StorageComment(
                            kind="column",
                            namespace=namespace,
                            table=storage.name,
                            name=field_name,
                            description=enum_description,
                        )
                    )
            default = field.default
            has_default = isinstance(default, CanonicalValue)
            default_value = default.root if isinstance(default, CanonicalValue) else None
            if default_value is not None and not isinstance(default_value, (str, int, float, bool)):
                unsupported.append(
                    f"{name}.{field_name}: structured default needs an explicit migration intervention"
                )
                default_value = None
            if default is not None and not isinstance(default, CanonicalValue):
                unsupported.append(
                    f"{name}.{field_name}: computed default requires an explicit database mapping"
                )
            columns.append(
                ColumnSnapshot.model_validate(
                    {
                        "name": field_name,
                        "type": kind,
                        "geometry": field.geometry,
                        "generated": None
                        if field.generated is None
                        else spatial_calculation(ir, field.generated.expression),
                        "nullable": bool(field.optional or field.nullable),
                        "has_default": has_default,
                        "default": default_value,
                    }
                )
            )
            relation = field.relation
            composite_covers_relation = composite_enforces_relation(ir, name, field_name)
            if (
                relation is not None
                and relation.enforcement == "foreign-key"
                and not composite_covers_relation
            ):
                target_name = relation.target.ref.removeprefix("#/schemas/")
                target = ir.schemas[target_name]
                if (
                    target.facets is None
                    or target.facets.storage is None
                    or target.facets.storage.name is None
                    or effective_storage_namespace(ir, target_name) is None
                ):
                    unsupported.append(
                        f"{name}.{field_name}: foreign key target has no concrete storage mapping"
                    )
                    continue
                if relation.description is not None:
                    comments.append(
                        StorageComment(
                            kind="constraint",
                            namespace=namespace,
                            table=storage.name,
                            name=constraint_name("fk", f"{name}.{field_name}"),
                            description=relation.description,
                        )
                    )
                foreign_keys.append(
                    ForeignKeySnapshot(
                        name=constraint_name("fk", f"{name}.{field_name}"),
                        columns=[field_name],
                        target_namespace=effective_storage_namespace(ir, target_name) or "",
                        target_table=target.facets.storage.name,
                        target_columns=[relation.target.field],
                        on_delete=relation.on_delete,
                        on_update=relation.on_update,
                    )
                )
        indexes = []
        for index in effective_storage_indexes(ir, name):
            predicate = None
            identity = f"{name}:{','.join(index.fields)}:{index.unique}"
            if index.nulls_not_distinct:
                identity += ":nulls-not-distinct"
            if index.method:
                identity += f":{index.method}"
            if index.operator_class is not None or index.text_search is not None:
                unsupported.append(
                    f"{name}: index {index.name or index.fields} names an operator class or a full-text "
                    "configuration, which requires a reviewed PostgreSQL mapping"
                )
                continue
            if index.unique and index.method is not None:
                unsupported.append(f"{name}: unique indexes require btree in PostgreSQL")
                continue
            if index.where is not None:
                condition = null_condition(ir, index.where)
                if condition is None:
                    unsupported.append(
                        f"{name}: partial index {index.name or index.fields} requires a reviewed predicate mapping"
                    )
                    continue
                predicate_field, is_null = condition
                predicate = NullPredicateSnapshot(field=predicate_field, is_null=is_null)
                identity += f":{predicate_field}:{is_null}"
            marker = soft_delete_marker(ir, name) if index.unique else None
            if marker is not None and predicate != NullPredicateSnapshot(
                field=marker, is_null=True
            ):
                if predicate is not None:
                    unsupported.append(
                        f"{name}: a unique rule cannot combine its condition with soft delete"
                    )
                    continue
                predicate = NullPredicateSnapshot(field=marker, is_null=True)
                identity += f":{marker}:True"
            if index.description is not None:
                comments.append(
                    StorageComment(
                        kind="index",
                        namespace=namespace,
                        name=index.name or constraint_name("idx", identity),
                        description=index.description,
                    )
                )
            indexes.append(
                IndexSnapshot(
                    name=index.name or constraint_name("idx", identity),
                    columns=list(index.fields),
                    unique=bool(index.unique),
                    nulls_not_distinct=bool(index.nulls_not_distinct),
                    method=index.method,
                    where=predicate,
                )
            )
        if any(
            constraint.kind not in {"references", "same-as"}
            for constraint in effective_storage_constraints(ir, name)
        ):
            unsupported.append(
                f"{name}: schema checks and advanced constraints require a reviewed PostgreSQL migration mapping"
            )
        for invariant in effective_invariants(ir, name):
            try:
                check = CheckSnapshot(
                    name=constraint_name("check", f"{name}:{invariant.name}"),
                    rule=check_rule(
                        ir,
                        invariant.rule,
                        [
                            PartitionColumn(
                                column.name,
                                column.type,
                                column.nullable,
                                column.generated is not None,
                            )
                            for column in columns
                        ],
                    ),
                )
                checks.append(check)
                if invariant.description is not None:
                    comments.append(
                        StorageComment(
                            kind="constraint",
                            namespace=namespace,
                            table=storage.name,
                            name=check.name,
                            description=invariant.description,
                        )
                    )
            except ValueError as exc:
                unsupported.append(
                    f"{name}: invariant {invariant.name} needs a reviewed PostgreSQL mapping: {exc}"
                )
        for view_name, declaration in sorted((schema.views or {}).items()):
            if declaration.lifecycle != "migrations":
                continue
            view = storage_view(ir, name, view_name, declaration)
            views.append(
                ViewSnapshot(
                    name=view.name,
                    namespace=view.namespace,
                    source_namespace=view.source_namespace,
                    source_table=view.source_table,
                    materialized=view.materialized,
                    columns=[
                        ViewColumnSnapshot(name=column.name, field=column.field)
                        for column in view.columns
                    ],
                    where=None
                    if view.where is None
                    else NullPredicateSnapshot(field=view.where.field, is_null=view.where.is_null),
                )
            )
        tables.append(
            TableSnapshot(
                schema_ref=f"#/schemas/{name}",
                namespace=namespace,
                name=storage.name,
                columns=sorted(columns, key=lambda column: column.name),
                primary_key=list(effective_primary_key(ir, name) or ()),
                indexes=sorted(indexes, key=lambda index: index.name),
                foreign_keys=sorted(foreign_keys, key=lambda key: key.name),
                checks=sorted(checks, key=lambda check: check.name),
            )
        )
    tables = composite_references(ir, store, tables, comments, unsupported)
    from dryv.engine.modules.generation.execution.storage import execution_tables

    tables.extend(execution_tables(ir, store))
    relation_names = [(table.namespace, table.name) for table in tables]
    relation_names.extend((view.namespace, view.name) for view in views)
    if len(set(relation_names)) != len(relation_names):
        unsupported.append("storage tables and views must have distinct names within a namespace")
    snapshot = StorageSnapshot(
        store=store,
        comments=sorted(
            comments,
            key=lambda item: (item.kind, item.namespace, item.table or "", item.name or ""),
        ),
        tables=tables,
        views=sorted(views, key=lambda view: (view.namespace, view.name)),
        extensions=sorted(extensions),
        unsupported=sorted(unsupported),
    )
    partitioning = store_partitioning(ir, store)
    if partitioning:
        from dryv.engine.modules.semantic.storage_partitioning import layout_keys

        from .partitioning import apply_partitioning

        result = apply_partitioning(snapshot, partitioning)
        for name, layout in partitioning.items():
            keys = layout_keys(layout)
            for constraint in effective_storage_constraints(ir, name):
                if constraint.kind == "no-overlap" and not keys.issubset(constraint.scope):
                    raise ValueError(f"{name}: no-overlap scope must include partition keys")
                if constraint.kind == "same-as" and not keys.issubset({"id", *constraint.match}):
                    raise ValueError(f"{name}: same-as target key must include partition keys")
                if constraint.kind == "references" and constraint.target is not None:
                    target_layout = partitioning.get(
                        constraint.target.ref.removeprefix("#/schemas/")
                    )
                    if target_layout is not None and not layout_keys(target_layout).issubset(
                        constraint.target_fields
                    ):
                        raise ValueError(
                            f"{name}: composite foreign key omits target partition keys"
                        )
        return result
    return snapshot
