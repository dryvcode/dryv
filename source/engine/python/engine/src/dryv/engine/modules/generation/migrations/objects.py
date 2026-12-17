"""Lower storage-owned objects from authoritative query/operation bodies."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations.objects import (
    CollectionIndexPlan,
    CollectionPlan,
    CustomImplementationPlan,
    DatabaseObjectsPlan,
    StoredHookPlan,
    StoredRoutinePlan,
    StoredViewPlan,
)
from dryv.engine.contracts.generation.usage.packs import OperationImplementationBinding
from dryv.engine.contracts.semantic import DryvIR, Operation
from dryv.engine.contracts.semantic.behavior.operations import OperationQuery
from dryv.engine.contracts.semantic.definitions.queries import Query
from dryv.engine.contracts.semantic.foundation.refs import QueryRef
from dryv.engine.modules.generation.persistence.planning import persistence_plan
from dryv.engine.modules.semantic.schemas import (
    effective_storage_namespace,
    effective_storage_store,
)


def database_objects_plan(
    ir: DryvIR, store: str, backend: str, bindings: list[OperationImplementationBinding]
) -> DatabaseObjectsPlan:
    plan = DatabaseObjectsPlan(store=store, backend=backend)
    for schema_name, schema in sorted(ir.schemas.items()):
        if effective_storage_store(ir, schema_name) != store:
            continue
        from dryv.engine.contracts.generation.context.persistence import StorageHookPlan
        from dryv.engine.modules.generation.persistence.schemas import schema_plan
        from dryv.engine.modules.semantic.storage_hooks import hooks_for, validate_storage_hooks

        validate_storage_hooks(ir, schema_name)
        if backend == "mongodb":
            from dryv.engine.modules.semantic.schemas import effective_fields
            from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
                effective_primary_key,
                effective_storage_indexes,
            )

            storage = None if schema.facets is None else schema.facets.storage
            if not schema.abstract and storage is not None and storage.name is not None:
                if storage.partitioning is not None:
                    raise ValueError(
                        "MongoDB does not implement PostgreSQL physical partition layouts"
                    )
                if storage.constraints:
                    raise ValueError(
                        "MongoDB storage constraints require an explicit compatible implementation"
                    )
                if any(
                    field.relation is not None and field.relation.enforcement == "foreign-key"
                    for _, field in effective_fields(ir, schema_name)
                ):
                    raise ValueError(
                        "MongoDB cannot enforce native foreign keys; choose an explicit reference guarantee"
                    )
                indexes = []
                for index in effective_storage_indexes(ir, schema_name):
                    if index.nulls_not_distinct:
                        raise ValueError(
                            "MongoDB null-equality uniqueness requires an explicit missing/null mapping"
                        )
                    if index.method not in {None, "btree"} or index.where is not None:
                        raise ValueError(
                            "MongoDB index requirements need an explicit compatible mapping"
                        )
                    indexes.append(
                        CollectionIndexPlan(
                            name=index.name or "idx_" + "_".join(index.fields),
                            fields=list(index.fields),
                            unique=bool(index.unique),
                        )
                    )
                plan.collections.append(
                    CollectionPlan(
                        id=f"#/schemas/{schema_name}",
                        name=storage.name,
                        schema_=schema_plan(ir, schema_name),
                        primary_key=list(effective_primary_key(ir, schema_name) or ()),
                        indexes=indexes,
                    )
                )

        for hook in hooks_for(ir, schema_name):
            name = hook.operation.ref.removeprefix("#/operations/")
            if (
                backend == "mongodb"
                and hook.coverage == "all-writes"
                and hook.timing != "after-commit"
            ):
                raise ValueError("MongoDB cannot provide synchronous all-write hooks")
            body = persistence_plan(ir, name, ir.operations[name])
            plan.hooks.append(
                StoredHookPlan(
                    id=f"#/schemas/{schema_name}/hooks/{hook.name}",
                    schema_=schema_plan(ir, schema_name),
                    hook=StorageHookPlan(definition=hook, operation=body),
                )
            )
        for name, view in sorted((schema.views or {}).items()):
            if view.lifecycle != "objects":
                continue
            query = ir.queries[view.query.ref.removeprefix("#/queries/")]
            if (
                not isinstance(query, Query)
                or query.parameters
                or query.page
                or query.pages
                or query.order
                or query.root.ref != f"#/schemas/{schema_name}"
            ):
                raise ValueError(
                    "stored views require a parameterless unordered read of their owning schema"
                )
            body = persistence_plan(
                ir,
                f"view:{schema_name}:{name}",
                Operation(
                    group=schema.group, query=OperationQuery(query=QueryRef(ref=view.query.ref))
                ),
            )
            if any(
                effective_storage_store(ir, item.id.removeprefix("#/schemas/")) != store
                for item in body.schemas
                if item.table is not None
            ):
                raise ValueError("stored views cannot cross canonical stores")
            namespace = view.namespace or effective_storage_namespace(ir, schema_name)
            if namespace is None:
                raise ValueError("stored view requires explicit storage namespace")
            plan.views.append(
                StoredViewPlan(
                    id=f"#/schemas/{schema_name}/views/{name}",
                    namespace=namespace,
                    name=name,
                    materialized=bool(view.materialized),
                    read=body,
                    dependencies=sorted(item.id for item in body.schemas if item.table),
                )
            )
    for binding in bindings:
        if binding.target == "application":
            if binding.module is not None and binding.symbol is not None:
                plan.implementations.append(
                    CustomImplementationPlan(
                        operation=binding.operation.ref,
                        module=binding.module,
                        symbol=binding.symbol,
                    )
                )
            continue
        name = binding.operation.ref.removeprefix("#/operations/")
        body = persistence_plan(ir, name, ir.operations[name])
        if body.store != store:
            raise ValueError("native routine binding must select its operation store")
        from dryv.engine.modules.generation.persistence.bindings import bind_implementations
        from dryv.engine.modules.generation.persistence.capabilities import validate_native_plan

        body = bind_implementations(body, bindings, root=False)
        if not binding.provided:
            validate_native_plan(body)
        assert binding.name is not None and binding.namespace is not None
        plan.routines.append(
            StoredRoutinePlan(
                id=binding.operation.ref,
                provided=binding.provided,
                namespace=binding.namespace,
                name=binding.name,
                kind=binding.target,
                operation=body,
            )
        )
    identities = [(view.namespace, view.name) for view in plan.views] + [
        (routine.namespace, routine.name) for routine in plan.routines
    ]
    if len(set(identities)) != len(identities):
        raise ValueError("database objects require distinct physical identities")
    return plan
