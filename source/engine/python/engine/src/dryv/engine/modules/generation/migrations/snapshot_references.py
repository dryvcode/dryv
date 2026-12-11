from __future__ import annotations

from dryv.engine.contracts.generation.migrations import (
    ForeignKeySnapshot,
    IndexSnapshot,
    StorageComment,
    TableSnapshot,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.schemas import (
    effective_fields,
)
from dryv.engine.modules.semantic.validation.definitions.schema_storage import (
    composite_enforces_relation,
    effective_storage_constraints,
)

from .snapshot_names import constraint_name


def composite_references(
    ir: DryvIR,
    store: str,
    tables: list[TableSnapshot],
    comments: list[StorageComment],
    unsupported: list[str],
) -> list[TableSnapshot]:
    # Composite references are canonical storage constraints; their target uniqueness is explicit meaning.
    by_ref = {table.schema_ref.removeprefix("#/schemas/"): table for table in tables}
    for name in list(by_ref):
        for constraint in effective_storage_constraints(ir, name):
            if constraint.kind not in {"references", "same-as"}:
                continue
            if constraint.kind == "references":
                assert constraint.target is not None
                target_name = constraint.target.ref.removeprefix("#/schemas/")
                local_fields, target_fields = constraint.fields, constraint.target_fields
            else:
                assert constraint.field is not None
                relation = dict(effective_fields(ir, name))[constraint.field].relation
                if relation is None:
                    unsupported.append(f"{name}: same-as requires a declared self reference")
                    continue
                target_name = name
                local_fields = [constraint.field, *constraint.match]
                target_fields = [relation.target.field, *constraint.match]
            composite_target = by_ref.get(target_name)
            if composite_target is None:
                unsupported.append(f"{name}: composite reference target must be in store {store}")
                continue
            if set(composite_target.primary_key) != set(target_fields) and not any(
                index.unique and index.where is None and set(index.columns) == set(target_fields)
                for index in composite_target.indexes
            ):
                supporting_index = IndexSnapshot(
                    name=constraint_name("unique", f"{target_name}:{','.join(target_fields)}"),
                    columns=target_fields,
                    unique=True,
                )
                composite_target = composite_target.model_copy(
                    update={
                        "indexes": sorted(
                            [*composite_target.indexes, supporting_index],
                            key=lambda item: item.name,
                        )
                    }
                )
                by_ref[target_name] = composite_target
            source = by_ref[name]
            source_fields = dict(effective_fields(ir, name))
            lifecycle = {
                (relation.on_delete, relation.on_update)
                for local, remote in zip(local_fields, target_fields, strict=True)
                if (relation := source_fields[local].relation) is not None
                and relation.target.ref == f"#/schemas/{target_name}"
                and relation.target.field == remote
                and composite_enforces_relation(ir, name, local)
            }
            if len(lifecycle) > 1:
                unsupported.append(f"{name}: composite reference lifecycle actions conflict")
                continue
            on_delete, on_update = next(iter(lifecycle), (None, None))
            foreign = ForeignKeySnapshot(
                name=constraint_name("fk", f"{name}:constraint:{constraint.name}"),
                columns=local_fields,
                target_namespace=composite_target.namespace,
                target_table=composite_target.name,
                target_columns=target_fields,
                on_delete=on_delete,
                on_update=on_update,
            )
            descriptions = {
                relation.description
                for local in local_fields
                if (relation := source_fields[local].relation) is not None
                and relation.description is not None
                and composite_enforces_relation(ir, name, local)
            }
            if constraint.description is None and len(descriptions) > 1:
                unsupported.append(
                    f"{name}: composite reference descriptions conflict; describe the named constraint"
                )
            description = (
                constraint.description
                if constraint.description is not None
                else next(iter(descriptions), None)
            )
            if description is not None:
                comments.append(
                    StorageComment(
                        kind="constraint",
                        namespace=source.namespace,
                        table=source.name,
                        name=foreign.name,
                        description=description,
                    )
                )
            by_ref[name] = source.model_copy(
                update={
                    "foreign_keys": sorted(
                        [*source.foreign_keys, foreign], key=lambda item: item.name
                    )
                }
            )
    return [by_ref[table.schema_ref.removeprefix("#/schemas/")] for table in tables]
