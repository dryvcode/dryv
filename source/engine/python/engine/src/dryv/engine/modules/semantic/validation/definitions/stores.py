from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.schemas import effective_fields, effective_storage_store
from dryv.engine.modules.semantic.validation.common import _child, _error
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .schema_storage import (
    composite_enforces_relation,
    effective_primary_key,
    effective_storage_indexes,
)


def validate_stores(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, group in ir.groups.items():
        if group.facets and group.facets.storage and group.facets.storage.store:
            key = group.facets.storage.store.ref.removeprefix("#/stores/")
            if key not in ir.stores:
                diagnostics.append(
                    _error(
                        "ir.store.missing",
                        f"group {name} selects undefined store {key}",
                        _child("#/groups", name, "facets", "storage", "store"),
                    )
                )
    for name, schema in ir.schemas.items():
        path = _child("#/schemas", name)
        stored = (
            schema.facets is not None and schema.facets.storage is not None and not schema.abstract
        )
        own_store = effective_storage_store(ir, name)
        if ir.stores and stored and schema.role != "entity":
            diagnostics.append(
                _error(
                    "ir.store.entity_required", "store placement applies to entity schemas", path
                )
            )
        if (
            schema.abstract
            and schema.facets is not None
            and schema.facets.storage is not None
            and schema.facets.storage.store is not None
        ):
            diagnostics.append(
                _error(
                    "ir.store.abstract_placement",
                    "assign stores on concrete entities or group defaults, not abstract storage rules",
                    path,
                )
            )
        if stored and ir.stores and own_store is None:
            diagnostics.append(
                _error(
                    "ir.store.unassigned",
                    f"persisted schema {name} needs an explicit store or group default",
                    path,
                )
            )
        if own_store is not None and own_store not in ir.stores:
            diagnostics.append(
                _error(
                    "ir.store.missing", f"schema {name} selects undefined store {own_store}", path
                )
            )
        for field_name, field in effective_fields(ir, name):
            relation = field.relation
            if relation is None:
                continue
            relation_path = _child(path, "fields", field_name, "relation")
            target_name = relation.target.ref.removeprefix("#/schemas/")
            target_store = effective_storage_store(ir, target_name)
            if relation.enforcement == "foreign-key":
                target_schema = ir.schemas.get(target_name)
                if (
                    ir.stores
                    and stored
                    and target_schema is not None
                    and (
                        target_schema.abstract
                        or target_schema.facets is None
                        or target_schema.facets.storage is None
                    )
                ):
                    diagnostics.append(
                        _error(
                            "ir.relation.non_persisted_target",
                            "a foreign key requires a concrete persisted target",
                            relation_path,
                        )
                    )
                if ir.stores and stored and target_name in ir.schemas:
                    target_field = relation.target.field
                    target_key = effective_primary_key(ir, target_name)
                    indexes = effective_storage_indexes(ir, target_name)
                    if (
                        not composite_enforces_relation(ir, name, field_name)
                        and target_key != (target_field,)
                        and not any(
                            index.unique and index.where is None and index.fields == [target_field]
                            for index in indexes
                        )
                    ):
                        diagnostics.append(
                            _error(
                                "ir.relation.non_unique_target",
                                f"foreign key target {target_name}.{target_field} must be a primary key or unconditional unique key",
                                relation_path,
                            )
                        )
                if relation.resolver is not None:
                    diagnostics.append(
                        _error(
                            "ir.relation.invalid_resolver",
                            "foreign keys cannot use an application resolver",
                            relation_path,
                        )
                    )
                if own_store is not None and target_store is not None and own_store != target_store:
                    diagnostics.append(
                        _error(
                            "ir.relation.cross_store_foreign_key",
                            f"{name}.{field_name} in store {own_store} cannot reference {target_name} in store {target_store} with a foreign key; declare enforcement: reference and a resolver",
                            relation_path,
                        )
                    )
            else:
                if relation.on_delete is not None or relation.on_update is not None:
                    diagnostics.append(
                        _error(
                            "ir.relation.reference_lifecycle",
                            "application references cannot declare SQL lifecycle actions; implement them through operations",
                            relation_path,
                        )
                    )
                resolver = relation.resolver
                if resolver is None and own_store is not None and own_store == target_store:
                    continue
                if resolver is None:
                    diagnostics.append(
                        _error(
                            "ir.relation.resolver_required",
                            "application reference requires an explicit application operation resolver",
                            relation_path,
                        )
                    )
                else:
                    app = ir.applications.get(
                        resolver.application.ref.removeprefix("#/applications/")
                    )
                    if (
                        app is not None
                        and target_store is not None
                        and not any(
                            access.store.ref == f"#/stores/{target_store}" and access.read
                            for access in app.stores
                        )
                    ):
                        diagnostics.append(
                            _error(
                                "ir.relation.resolver_store_inaccessible",
                                f"resolver application needs read access to target store {target_store}",
                                relation_path,
                            )
                        )
                    if (
                        app is None
                        or resolver.operation.ref not in {op.ref for op in app.provides}
                        or resolver.operation.ref.removeprefix("#/operations/") not in ir.operations
                    ):
                        diagnostics.append(
                            _error(
                                "ir.relation.resolver_unavailable",
                                "resolver must name an existing application and an operation it provides",
                                relation_path,
                            )
                        )
    for name, application in ir.applications.items():
        seen: set[str] = set()
        for access in application.stores:
            key = access.store.ref.removeprefix("#/stores/")
            if key not in ir.stores or key in seen:
                diagnostics.append(
                    _error(
                        "ir.application.invalid_store_access",
                        f"application {name} references an undefined or duplicate store {key}",
                        _child("#/applications", name, "stores"),
                    )
                )
            seen.add(key)
    return diagnostics
