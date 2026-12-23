from __future__ import annotations

from pydantic import JsonValue

from dryv.engine.contracts.generation.context.migrations import (
    MigrationChangeContext,
    MigrationColumnContext,
    MigrationCommentContext,
    MigrationContext,
    MigrationIndexTermContext,
    MigrationPredicateContext,
    MigrationViewColumnContext,
    MigrationViewContext,
)
from dryv.engine.contracts.generation.migrations import (
    ColumnSnapshot,
    MigrationRenderedRelease,
    MigrationRenderedStep,
    MigrationRenderRequest,
)
from dryv.engine.contracts.generation.templates import (
    RendererContext,
    TemplateAnalysisRequest,
    TemplateRenderRequest,
    TemplateSnapshot,
)
from dryv.engine.modules.generation.context.projection.requests import (
    RequestedField,
    compile_request_tree,
)
from dryv.engine.modules.generation.rendering import RendererPort
from dryv.engine.modules.generation.templates.paths import InvocationEnvelope, validate_requirements

from .checks import check_context
from .partition_context import partition_context
from .partitioning import PartitionPlacement
from .snapshot import content_digest


def _column(column: ColumnSnapshot) -> MigrationColumnContext:
    value = column.default
    kind = (
        "null"
        if value is None
        else "boolean"
        if isinstance(value, bool)
        else "number"
        if isinstance(value, (int, float))
        else "string"
    )
    sql_type: str = column.type
    if column.geometry is not None:
        geometry = column.geometry
        shape = "geometry" if geometry.shape == "any" else geometry.shape
        dimensions = (geometry.dimensions or "xy")[2:]
        sql_type = f"geometry({shape}{dimensions}, {geometry.srid})"
    return MigrationColumnContext(
        name=column.name,
        type=sql_type,
        nullable=column.nullable,
        has_default=column.has_default,
        value_kind=kind,
        value_text="" if value is None else str(value),
        generated_function=None
        if column.generated is None
        else {
            "envelope": "ST_Envelope",
            "centroid": "ST_Centroid",
            "area": "ST_Area",
        }[column.generated.function],
        generated_field=None if column.generated is None else column.generated.field,
    )


def _project(value: JsonValue, children: tuple[RequestedField, ...]) -> JsonValue:
    """Demand projection exclusively at the final renderer JSON encoding boundary."""
    if isinstance(value, list):
        return [_project(item, children) for item in value]
    if not isinstance(value, dict):
        return value
    output: dict[str, JsonValue] = {}
    for child in children:
        nested = value.get(child.name)
        output[child.name] = nested if child.subtree else _project(nested, child.children)
    return output


async def render_migration(
    request: MigrationRenderRequest, renderer: RendererPort
) -> MigrationRenderedRelease:
    plan = request.plan
    if not plan.ready or plan.issues or plan.after.unsupported:
        raise ValueError("migration plan has unresolved issues")
    expected_id = content_digest(
        {
            "store": plan.store,
            "database": plan.database,
            "before": plan.before.model_dump(mode="json"),
            "after": plan.after.model_dump(mode="json"),
            "changes": [change.model_dump(mode="json") for change in plan.changes],
            "interventions": [item.model_dump(mode="json") for item in plan.interventions],
        }
    )
    if expected_id != plan.id:
        raise ValueError("migration plan digest mismatch")
    pack = request.pack.migrations
    if pack is None:
        raise ValueError("selected pack does not declare migration templates")
    interventions = {item.change_id: item for item in plan.interventions}
    unsupported = {
        change.kind
        for change in plan.changes
        if change.id not in interventions or interventions[change.id].generated_drop_check
    } - set(pack.supports)
    if "field-checks" not in pack.supports:
        for change in plan.changes:
            if change.id in interventions or change.kind != "add-check" or change.check is None:
                continue
            if any(
                token.kind in {"character-count", "element-count", "enum-array"}
                or token.operator == "matches"
                for token in check_context(change.check).tokens
            ):
                raise ValueError("migration pack must support field-checks for this plan")
    if "index-conditions" not in pack.supports:
        for change in plan.changes:
            if change.id in interventions or change.index is None:
                continue
            predicate = change.index.where
            if predicate is not None and (predicate.additional or predicate.boolean is not None):
                raise ValueError("migration pack must support index-conditions for this plan")
    if unsupported:
        raise ValueError(
            f"migration pack does not support {sorted(unsupported)}; provide explicit SQL interventions"
        )
    snapshot = TemplateSnapshot(
        provider=await renderer.provider(pack.renderer),
        root=pack.up,
        resources=tuple(sorted(request.resources, key=lambda resource: resource.source)),
    )
    analysis = await renderer.analyze(TemplateAnalysisRequest(snapshot=snapshot))
    if analysis.identity != snapshot.identity or any(
        item.severity == "error" for item in analysis.diagnostics
    ):
        raise ValueError("migration template analysis failed or changed identity")
    validated = validate_requirements(analysis.requirements, InvocationEnvelope())
    tree = compile_request_tree(validated)
    if any(root.segments != ("migration",) for root in tree.roots):
        raise ValueError("migration templates may request only the typed migration context")
    steps = []
    for change in plan.changes:
        intervention = interventions.get(change.id)
        if intervention and intervention.generated_drop_check and change.kind != "drop-check":
            raise ValueError("generated approval only applies to drop-check")
        if change.intervention_required and intervention is None:
            raise ValueError(f"change {change.id} needs a verified intervention")
        foreign = change.foreign_key
        index = change.index
        view = change.view
        context_change = MigrationChangeContext(
            previous_name=change.previous_name,
            check=None if change.check is None else check_context(change.check),
            comment=None
            if change.comment is None
            else MigrationCommentContext(
                kind=change.comment.kind,
                namespace=change.comment.namespace,
                table=change.comment.table,
                name=change.comment.name,
                description=change.comment.description,
            ),
            id=change.id,
            kind=change.kind,
            namespace=change.namespace,
            table=change.table,
            partition_strategy=None
            if change.definition is None or change.definition.partitioning is None
            else change.definition.partitioning.strategy,
            partition_keys=[]
            if change.definition is None or change.definition.partitioning is None
            else change.definition.partitioning.keys,
            partition=None
            if change.partition is None
            else partition_context(
                PartitionPlacement(change.table, change.partition, change.partition_depth)
            ),
            columns=[
                _column(column)
                for column in (
                    change.definition.columns
                    if change.kind == "create-table" and change.definition
                    else [change.column]
                    if change.column
                    else []
                )
            ],
            primary_key=change.definition.primary_key if change.definition else [],
            index_name=None if index is None else index.name,
            index_columns=[] if index is None else index.columns,
            index_unique=False if index is None else index.unique,
            index_full_text=index is not None and index.full_text,
            index_nulls_not_distinct=False if index is None else index.nulls_not_distinct,
            index_method=(index.method or "btree") if index else "btree",
            index_where=[]
            if index is None or index.where is None
            else [
                MigrationIndexTermContext(
                    field=term.field,
                    is_null=term.is_null,
                    boolean=term.boolean,
                    negated=term.negated,
                )
                for term in (index.where, *index.where.additional)
            ],
            extension=change.extension,
            view=None
            if view is None
            else MigrationViewContext(
                source_namespace=view.source_namespace,
                source_table=view.source_table,
                materialized=view.materialized,
                columns=[
                    MigrationViewColumnContext(name=column.name, field=column.field)
                    for column in view.columns
                ],
                where=None
                if view.where is None
                else MigrationPredicateContext(field=view.where.field, is_null=view.where.is_null),
            ),
            foreign_key_name=None if foreign is None else foreign.name,
            foreign_key_columns=[] if foreign is None else foreign.columns,
            target_namespace=None if foreign is None else foreign.target_namespace,
            target_table=None if foreign is None else foreign.target_table,
            target_columns=[] if foreign is None else foreign.target_columns,
            on_delete=None if foreign is None else foreign.on_delete,
            on_update=None if foreign is None else foreign.on_update,
            manual_sql=None if intervention is None else intervention.sql,
            verify_sql=None if intervention is None else intervention.verify_sql,
            transactional=True if intervention is None else intervention.transactional,
            destructive=change.kind
            in {
                "drop-column",
                "drop-table",
                "alter-column",
                "change-primary-key",
                "change-partitioning",
            }
            or (intervention is not None and intervention.destructive),
        )
        context = MigrationContext(id=plan.id, store=plan.store, changes=[context_change])
        encoded = context.model_dump(mode="json")
        root = tree.root("migration")
        projected = (
            encoded
            if root is not None and root.subtree
            else _project(encoded, () if root is None else root.children)
        )
        result = await renderer.render(
            TemplateRenderRequest(
                request_id=f"{plan.id}:{change.id}",
                snapshot=snapshot,
                identity=analysis.identity,
                context=RendererContext({"migration": projected}),
            )
        )
        if result.identity != snapshot.identity:
            raise ValueError("migration render identity changed")
        steps.append(
            MigrationRenderedStep(
                id=change.id,
                sql=result.content,
                verify_sql=context_change.verify_sql,
                transactional=context_change.transactional,
                destructive=context_change.destructive,
            )
        )
    return MigrationRenderedRelease(
        plan=plan, pack_digest=content_digest(request.pack.model_dump(mode="json")), steps=steps
    )
