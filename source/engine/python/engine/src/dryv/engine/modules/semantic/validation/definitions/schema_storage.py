from __future__ import annotations

from hashlib import sha256

from dryv.engine.contracts.semantic import (
    DryvIR,
    SchemaStorage,
    SchemaStorageConstraint,
    SchemaStorageIndex,
)
from dryv.engine.contracts.semantic.behavior.persistence import Mutation
from dryv.engine.contracts.semantic.definitions.partitioning import PostgresPartitioning
from dryv.engine.contracts.semantic.definitions.schema_storage import SchemaStorageLookup
from dryv.engine.contracts.semantic.definitions.schemas import SchemaUnique
from dryv.engine.modules.semantic.invariant_forms import index_conditions, spatial_calculation
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.validation.common import (
    _child,
    _effective_field_names,
    _error,
    _registry_name,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _local_storage(ir: DryvIR, schema_name: str) -> SchemaStorage | None:
    schema = ir.schemas.get(schema_name)
    if schema is None or schema.facets is None:
        return None
    return schema.facets.storage


def _storage_ancestors(
    ir: DryvIR,
    schema_name: str,
    seen: frozenset[str] = frozenset(),
) -> tuple[tuple[str, SchemaStorage], ...]:
    if schema_name in seen:
        return ()
    schema = ir.schemas.get(schema_name)
    if schema is None or schema.extends is None:
        return ()
    parent_name = _registry_name(schema.extends.ref, "schemas")
    if parent_name is None:
        return ()
    parent = ir.schemas.get(parent_name)
    if parent is None:
        return ()
    inherited = _storage_ancestors(ir, parent_name, seen | {schema_name})
    storage = _local_storage(ir, parent_name)
    if storage is None:
        return inherited
    return (*inherited, (parent_name, storage))


def effective_primary_key(ir: DryvIR, schema_name: str) -> tuple[str, ...] | None:
    for _, storage in _storage_ancestors(ir, schema_name):
        if storage.primary_key is not None:
            return tuple(storage.primary_key)
    local = _local_storage(ir, schema_name)
    if local is not None and local.primary_key is not None:
        return tuple(local.primary_key)
    return None


def effective_uniques(ir: DryvIR, schema_name: str) -> tuple[tuple[str, SchemaUnique], ...]:
    """Each unique rule of a schema and its ancestors, with the name its enforcement carries."""

    rules: list[SchemaUnique] = []
    name: str | None = schema_name
    seen: set[str] = set()
    while name is not None and name not in seen and name in ir.schemas:
        seen.add(name)
        schema = ir.schemas[name]
        rules = [*(schema.unique or []), *rules]
        name = None if schema.extends is None else _registry_name(schema.extends.ref, "schemas")
    return tuple((_unique_name(schema_name, rule), rule) for rule in rules)


def reachable_uniques(ir: DryvIR, mutation: Mutation) -> tuple[tuple[str, SchemaUnique], ...]:
    """A patch can introduce a conflict by changing a key or entering a partial index."""
    target = mutation.target.ref.removeprefix("#/schemas/")
    rules = effective_uniques(ir, target)
    if mutation.kind == "create":
        return rules
    if mutation.kind != "update" or not rules:
        return ()
    changed = {item.field.field for item in mutation.set}
    for name, field in effective_fields(ir, target):
        if field.generated is not None:
            source = spatial_calculation(ir, field.generated.expression)
            if source is None or source.field in changed:
                changed.add(name)

    def reachable(rule: SchemaUnique) -> bool:
        if changed.intersection(rule.fields):
            return True
        if rule.when is None:
            return False
        terms = index_conditions(ir, rule.when)
        # An opaque predicate cannot prove that a conflict is unreachable.
        return not terms or any(term.field in changed for term in terms)

    return tuple((name, rule) for name, rule in rules if reachable(rule))


def _unique_name(schema_name: str, rule: SchemaUnique) -> str:
    parts = [schema_name.replace(".", "_"), *rule.fields]
    if rule.when is not None:
        parts.append(rule.when.ref.rsplit("/", 1)[-1].replace(".", "_"))
    name = "_".join([*parts, "unique"]).lower()
    # PostgreSQL truncates longer identifiers, which would break matching a failure to its rule.
    if len(name) <= 63:
        return name
    return f"{name[:54]}_{sha256(name.encode()).hexdigest()[:8]}"


def effective_storage_indexes(
    ir: DryvIR,
    schema_name: str,
) -> tuple[SchemaStorageIndex, ...]:
    indexes: list[SchemaStorageIndex] = []
    for _, storage in _storage_ancestors(ir, schema_name):
        indexes.extend(storage.indexes or [])
    local = _local_storage(ir, schema_name)
    if local is not None:
        indexes.extend(local.indexes or [])
    schema = ir.schemas.get(schema_name)
    if schema is not None and not schema.abstract:
        indexes.extend(
            SchemaStorageIndex(fields=rule.fields, unique=True, where=rule.when, name=name)
            for name, rule in effective_uniques(ir, schema_name)
        )
    return tuple(indexes)


def effective_storage_lookups(ir: DryvIR, schema_name: str) -> tuple[SchemaStorageLookup, ...]:
    lookups: list[SchemaStorageLookup] = []
    for _, storage in _storage_ancestors(ir, schema_name):
        lookups.extend(storage.lookups or [])
    local = _local_storage(ir, schema_name)
    if local is not None:
        lookups.extend(local.lookups or [])
    return tuple(lookups)


def effective_storage_constraints(
    ir: DryvIR,
    schema_name: str,
) -> tuple[SchemaStorageConstraint, ...]:
    constraints: list[SchemaStorageConstraint] = []
    for _, storage in _storage_ancestors(ir, schema_name):
        constraints.extend(storage.constraints or [])
    local = _local_storage(ir, schema_name)
    if local is not None:
        constraints.extend(local.constraints or [])
    return tuple(constraints)


def effective_storage_partitioning(ir: DryvIR, schema_name: str) -> PostgresPartitioning | None:
    for _, storage in _storage_ancestors(ir, schema_name):
        if storage.partitioning is not None:
            return storage.partitioning
    local = _local_storage(ir, schema_name)
    return None if local is None else local.partitioning


def store_partitioning(ir: DryvIR, store: str) -> dict[str, PostgresPartitioning]:
    from dryv.engine.modules.semantic.schemas import effective_storage_store

    return {
        name: layout
        for name, schema in ir.schemas.items()
        if not schema.abstract
        and effective_storage_store(ir, name) == store
        and (layout := effective_storage_partitioning(ir, name)) is not None
    }


def relation_key_pairs(
    ir: DryvIR, schema_name: str, field_name: str, *, constrained_only: bool = False
) -> tuple[tuple[str, str], ...]:
    """The owning reference first, then the required columns that qualify it."""
    from dryv.engine.modules.semantic.schemas import effective_fields

    fields = dict(effective_fields(ir, schema_name))
    field = fields.get(field_name)
    relation = None if field is None else field.relation
    if relation is None:
        return ()
    anchor = (field_name, relation.target.field)
    covered = False
    pairs: set[tuple[str, str]] = set()
    for constraint in effective_storage_constraints(ir, schema_name):
        if (
            constraint.kind == "same-as"
            and constraint.field == field_name
            and relation.target.ref == f"#/schemas/{schema_name}"
        ):
            companions = [(name, name) for name in constraint.match]
        elif (
            constraint.kind == "references"
            and constraint.target is not None
            and constraint.target.ref == relation.target.ref
            and len(constraint.fields) == len(constraint.target_fields)
        ):
            columns = list(zip(constraint.fields, constraint.target_fields, strict=True))
            if anchor not in columns:
                continue
            companions = [pair for pair in columns if pair != anchor]
        else:
            continue
        if all(
            name in fields and not fields[name].nullable and not fields[name].optional
            for name, _ in companions
        ):
            covered = True
            pairs.update(companions)
    if constrained_only and not covered:
        return ()
    return (anchor, *sorted(pairs))


def composite_enforces_relation(ir: DryvIR, schema_name: str, field_name: str) -> bool:
    return bool(relation_key_pairs(ir, schema_name, field_name, constrained_only=True))


def validate_storage(
    ir: DryvIR,
    schema_name: str,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    schema = ir.schemas[schema_name]
    local = _local_storage(ir, schema_name)
    ancestors = _storage_ancestors(ir, schema_name)
    if local is None and not ancestors:
        return []

    diagnostics: list[RuntimeIRDiagnostic] = []
    storage_path = _child(path, "facets", "storage")
    field_names = _effective_field_names(ir, schema_name)

    for ancestor_name, ancestor_storage in ancestors:
        ancestor_schema = ir.schemas[ancestor_name]
        if not ancestor_schema.abstract and ancestor_storage.name is not None:
            diagnostics.append(
                _error(
                    "ir.storage.concrete_parent_terminal",
                    f"stored concrete schema {ancestor_name!r} cannot have descendants",
                    _child(path, "extends"),
                )
            )

    inherited_primary: tuple[str, ...] | None = None
    inherited_indexes: list[SchemaStorageIndex] = []
    for _, storage in ancestors:
        if storage.primary_key is not None and inherited_primary is None:
            inherited_primary = tuple(storage.primary_key)
        inherited_indexes.extend(storage.indexes or [])

    if not schema.abstract:
        if local is None or local.name is None:
            diagnostics.append(
                _error(
                    "ir.storage.concrete_name_required",
                    "concrete schema inheriting or declaring storage rules must complete storage with a local name",
                    storage_path,
                )
            )
    elif local is not None and local.name is not None:
        diagnostics.append(
            _error(
                "ir.storage.abstract_name_forbidden",
                "abstract schema storage rules must not declare a concrete storage name",
                _child(storage_path, "name"),
            )
        )

    if local is not None and local.primary_key is not None and inherited_primary is not None:
        diagnostics.append(
            _error(
                "ir.storage.inherited_primary_key_redefinition",
                "an inherited primary key must remain implicit and cannot be redefined",
                _child(storage_path, "primary_key"),
            )
        )

    inherited_partitioning = [
        storage.partitioning for _, storage in ancestors if storage.partitioning is not None
    ]
    if local is not None and local.partitioning is not None and inherited_partitioning:
        diagnostics.append(
            _error(
                "ir.storage.inherited_partitioning_redefinition",
                "an inherited partition layout cannot be redefined",
                _child(storage_path, "partitioning"),
            )
        )
    layout = effective_storage_partitioning(ir, schema_name)
    if layout is not None:
        pending = [(layout, 0)]
        count = 0
        while pending:
            node, depth = pending.pop()
            count += len(node.partitions)
            if depth >= 4 or count > 1024:
                diagnostics.append(
                    _error(
                        "ir.storage.partitioning_limits",
                        "partitioning exceeds four levels or 1024 explicit children",
                        _child(storage_path, "partitioning"),
                    )
                )
                break
            for key in node.keys:
                if key not in field_names:
                    diagnostics.append(
                        _error(
                            "ir.storage.partition_key_unresolved",
                            f"partition key {key!r} does not resolve",
                            _child(storage_path, "partitioning"),
                        )
                    )
            pending.extend(
                (item.partitioning, depth + 1)
                for item in node.partitions
                if item.partitioning is not None
            )

    if layout is not None:
        from dryv.engine.modules.semantic.storage_partitioning import (
            layout_keys,
            normalize_partitioning,
            partition_columns,
        )

        try:
            normalized = normalize_partitioning(layout, partition_columns(ir, schema_name))
            keys = layout_keys(normalized)
            primary_key = effective_primary_key(ir, schema_name)
            if primary_key is not None and not keys.issubset(primary_key):
                raise ValueError("primary key must include every partition key")
            if any(
                index.unique and not keys.issubset(index.fields)
                for index in effective_storage_indexes(ir, schema_name)
            ):
                raise ValueError("unique indexes must include every partition key")
        except (ValueError, OverflowError) as exc:
            diagnostics.append(
                _error(
                    "ir.storage.partitioning_invalid",
                    str(exc),
                    _child(storage_path, "partitioning"),
                )
            )

    primary = inherited_primary
    if primary is None and local is not None and local.primary_key is not None:
        primary = tuple(local.primary_key)
    for position, field_name in enumerate(primary or ()):
        if field_name not in field_names:
            diagnostics.append(
                _error(
                    "ir.storage.field_unresolved",
                    f"primary key field {field_name!r} does not resolve on the effective schema",
                    _child(storage_path, "primary_key", str(position)),
                )
            )

    inherited_signatures = {index.signature() for index in inherited_indexes}
    inherited_names = {index.name for index in inherited_indexes if index.name is not None}
    for position, index in enumerate((local.indexes if local is not None else None) or []):
        index_path = _child(storage_path, "indexes", str(position))
        signature = index.signature()
        if signature in inherited_signatures:
            diagnostics.append(
                _error(
                    "ir.storage.inherited_index_redefinition",
                    "an inherited index must remain implicit and cannot be redefined",
                    index_path,
                )
            )
        if index.name is not None and index.name in inherited_names:
            diagnostics.append(
                _error(
                    "ir.storage.inherited_index_name_redefinition",
                    f"inherited index name {index.name!r} cannot be reused",
                    _child(index_path, "name"),
                )
            )
        for field_position, field_name in enumerate(index.fields):
            if field_name not in field_names:
                diagnostics.append(
                    _error(
                        "ir.storage.field_unresolved",
                        f"index field {field_name!r} does not resolve on the effective schema",
                        _child(index_path, "fields", str(field_position)),
                    )
                )
    for position, lookup in enumerate((local.lookups if local is not None else None) or []):
        for slot in ("by", "order"):
            for field_position, field_name in enumerate(getattr(lookup, slot)):
                if field_name not in field_names:
                    diagnostics.append(
                        _error(
                            "ir.storage.field_unresolved",
                            f"lookup {slot} field {field_name!r} does not resolve on the effective schema",
                            _child(
                                storage_path, "lookups", str(position), slot, str(field_position)
                            ),
                        )
                    )
    for position, constraint in enumerate((local.constraints if local is not None else None) or []):
        constraint_path = _child(storage_path, "constraints", str(position))
        slots: list[tuple[str, str]] = [("scope", name) for name in constraint.scope]
        slots.extend(("fields", name) for name in constraint.fields)
        if constraint.target is not None:
            target_name = constraint.target.ref.removeprefix("#/schemas/")
            target_fields = _effective_field_names(ir, target_name)
            diagnostics.extend(
                _error(
                    "ir.storage.field_unresolved",
                    f"constraint target field {name!r} does not resolve on schema {target_name!r}",
                    _child(constraint_path, "target_fields", str(index)),
                )
                for index, name in enumerate(constraint.target_fields)
                if name not in target_fields
            )
        slots.extend(("match", name) for name in constraint.match)
        for slot, value in (
            ("start", constraint.start),
            ("end", constraint.end),
            ("field", constraint.field),
        ):
            if value:
                slots.append((slot, value))
        for slot, field_name in slots:
            if field_name not in field_names:
                diagnostics.append(
                    _error(
                        "ir.storage.field_unresolved",
                        f"constraint {slot} field {field_name!r} does not resolve on the effective schema",
                        _child(constraint_path, slot),
                    )
                )
    return diagnostics
