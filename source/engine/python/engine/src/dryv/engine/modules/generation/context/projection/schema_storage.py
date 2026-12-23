from __future__ import annotations

from typing import TYPE_CHECKING

from dryv.engine.contracts.semantic.definitions.schema_storage import SchemaStorageLookup
from dryv.engine.contracts.semantic.definitions.schemas import (
    SchemaStorage,
    SchemaStorageConstraint,
    SchemaStorageIndex,
)
from dryv.engine.modules.generation.context.models import ContextTypeRef

from .links import project_semantic_link, semantic_link_source
from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .requests import RequestedField, requested_children
from .semantic_base import _object, _optional_scalar

if TYPE_CHECKING:
    from .semantic_schema import SemanticSchemaProjector


def lookup_seek_order(
    lookup: SchemaStorageLookup, primary_key: tuple[str, ...] | None
) -> tuple[str, ...]:
    """Stable order within a fixed equality scope. No key means no seek guarantee."""
    if not primary_key:
        return ()
    columns = dict.fromkeys((*lookup.order, *primary_key))
    return tuple(name for name in columns if name not in lookup.by)


def project_schema_storage(
    self: SemanticSchemaProjector,
    source: SchemaStorage,
    namespace: str | None,
    store: str | None,
    primary_key: tuple[str, ...] | None,
    indexes: tuple[SchemaStorageIndex, ...],
    lookups: tuple[SchemaStorageLookup, ...],
    constraints: tuple[SchemaStorageConstraint, ...],
    request: RequestedField,
) -> ProjectedObject:
    fields: list[ProjectedField] = []
    for child in requested_children(request, ContextTypeRef("schema-storage")):
        if child.name == "name":
            fields.append(ProjectedField("name", _optional_scalar(source.name)))
        elif child.name == "renamed_from":
            fields.append(ProjectedField("renamed_from", _optional_scalar(source.renamed_from)))
        elif child.name == "store":
            fields.append(ProjectedField("store", _optional_scalar(store)))
        elif child.name == "namespace":
            fields.append(ProjectedField("namespace", _optional_scalar(namespace)))
        elif child.name == "partitioning":
            from dryv.engine.modules.generation.migrations.partition_context import (
                table_partition_context,
            )

            from .partitioning import project_table_partitioning
            from .storage_snapshots import request_storage_snapshot

            table = (
                None
                if store is None
                else next(
                    (
                        item
                        for item in request_storage_snapshot(self.session.ir, store).tables
                        if item.namespace == namespace and item.name == source.name
                    ),
                    None,
                )
            )
            fields.append(
                ProjectedField(
                    "partitioning",
                    ProjectedNull()
                    if table is None or table.partitioning is None
                    else project_table_partitioning(table_partition_context(table), child),
                )
            )
        elif child.name == "kind":
            fields.append(ProjectedField("kind", ProjectedScalar(source.kind)))
        elif child.name == "primary_key":
            # The effective key: the schema's own, else the one it inherits.
            keys = []
            for name in primary_key or source.primary_key or []:
                keys.append(self.names.project(name, child))
            fields.append(ProjectedField("primary_key", ProjectedCollection(tuple(keys))))
        elif child.name == "indexes":
            items = []
            for index in indexes:
                item_fields: list[ProjectedField] = []
                for requested in requested_children(child, ContextTypeRef("schema-storage-index")):
                    if requested.name == "name":
                        item_fields.append(ProjectedField("name", _optional_scalar(index.name)))
                    elif requested.name == "description":
                        item_fields.append(
                            ProjectedField("description", _optional_scalar(index.description))
                        )
                    elif requested.name == "fields":
                        item_fields.append(
                            ProjectedField(
                                "fields",
                                ProjectedCollection(
                                    tuple(
                                        self.names.project(name, requested) for name in index.fields
                                    )
                                ),
                            )
                        )
                    elif requested.name == "nulls_not_distinct":
                        item_fields.append(
                            ProjectedField(
                                "nulls_not_distinct",
                                ProjectedScalar(index.nulls_not_distinct is True),
                            )
                        )
                    elif requested.name == "unique":
                        item_fields.append(
                            ProjectedField("unique", ProjectedScalar(index.unique is True))
                        )
                    elif requested.name == "method":
                        item_fields.append(
                            ProjectedField("method", ProjectedScalar(index.method or "btree"))
                        )
                    elif requested.name in ("operator_class", "text_search"):
                        item_fields.append(
                            ProjectedField(
                                requested.name, _optional_scalar(getattr(index, requested.name))
                            )
                        )
                    elif requested.name == "where":
                        item_fields.append(
                            ProjectedField(
                                "where",
                                self._project_storage_predicate(index.where, requested),
                            )
                        )
                items.append(_object(item_fields))
            fields.append(ProjectedField("indexes", ProjectedCollection(tuple(items))))
        elif child.name == "lookups":
            lookup_items = []
            for lookup in lookups:
                lookup_fields: list[ProjectedField] = []
                for requested in requested_children(child, ContextTypeRef("schema-storage-lookup")):
                    if requested.name == "description":
                        lookup_fields.append(
                            ProjectedField("description", _optional_scalar(lookup.description))
                        )
                    elif requested.name in ("by", "order", "seek_order"):
                        names = (
                            lookup_seek_order(lookup, primary_key)
                            if requested.name == "seek_order"
                            else getattr(lookup, requested.name)
                        )
                        lookup_fields.append(
                            ProjectedField(
                                requested.name,
                                ProjectedCollection(
                                    tuple(self.names.project(name, requested) for name in names)
                                ),
                            )
                        )
                lookup_items.append(_object(lookup_fields))
            fields.append(ProjectedField("lookups", ProjectedCollection(tuple(lookup_items))))
        elif child.name == "constraints":
            constraint_items = []
            for constraint in constraints:
                constraint_fields: list[ProjectedField] = []
                for requested in requested_children(
                    child, ContextTypeRef("schema-storage-constraint")
                ):
                    if requested.name == "name":
                        constraint_fields.append(
                            ProjectedField("name", self.names.project(constraint.name, requested))
                        )
                    elif requested.name == "description":
                        constraint_fields.append(
                            ProjectedField("description", _optional_scalar(constraint.description))
                        )
                    elif requested.name == "kind":
                        constraint_fields.append(
                            ProjectedField("kind", ProjectedScalar(constraint.kind))
                        )
                    elif requested.name == "scope":
                        constraint_fields.append(
                            ProjectedField(
                                "scope",
                                ProjectedCollection(
                                    tuple(
                                        self.names.project(name, requested)
                                        for name in constraint.scope
                                    )
                                ),
                            )
                        )
                    elif requested.name in ("start", "end", "field"):
                        value = getattr(constraint, requested.name)
                        constraint_fields.append(
                            ProjectedField(
                                requested.name,
                                ProjectedNull()
                                if value is None
                                else self.names.project(value, requested),
                            )
                        )
                    elif requested.name in ("fields", "target_fields"):
                        constraint_fields.append(
                            ProjectedField(
                                requested.name,
                                ProjectedCollection(
                                    tuple(
                                        self.names.project(name, requested)
                                        for name in getattr(constraint, requested.name)
                                    )
                                ),
                            )
                        )
                    elif requested.name == "target":
                        constraint_fields.append(
                            ProjectedField(
                                "target",
                                ProjectedNull()
                                if constraint.target is None
                                else project_semantic_link(
                                    semantic_link_source(constraint.target.ref),
                                    requested,
                                    self.names,
                                ),
                            )
                        )
                    elif requested.name == "where":
                        constraint_fields.append(
                            ProjectedField(
                                "where",
                                self._project_storage_predicate(constraint.where, requested),
                            )
                        )
                    elif requested.name == "match":
                        constraint_fields.append(
                            ProjectedField(
                                "match",
                                ProjectedCollection(
                                    tuple(
                                        self.names.project(name, requested)
                                        for name in constraint.match
                                    )
                                ),
                            )
                        )
                constraint_items.append(_object(constraint_fields))
            fields.append(
                ProjectedField("constraints", ProjectedCollection(tuple(constraint_items)))
            )
    return _object(fields)
