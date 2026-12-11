from __future__ import annotations

from dryv.engine.modules.generation.context.models import ContextTypeRef

from .models import (
    ProjectedCollection,
    ProjectedField,
    ProjectedNull,
    ProjectedObject,
    ProjectedScalar,
)
from .partitioning import project_partitioning
from .requests import RequestedField, requested_children
from .session import ProjectionSession
from .session_error import ContextProjectionError


def project_pack_connection(
    session: ProjectionSession, request: RequestedField
) -> ProjectedObject | ProjectedNull:
    activation = session.usage.packs[session.pack.activation]
    store_name = (
        None if activation.store is None else activation.store.ref.removeprefix("#/stores/")
    )
    connection = None if store_name is None else session.usage.stores.get(store_name)
    store = None if store_name is None else session.ir.stores.get(store_name)
    if connection is None:
        return ProjectedNull()
    values = {
        "driver": connection.driver,
        "database": connection.database,
        "runtime_env": connection.runtime_env,
    }
    fields = []
    for child in requested_children(request, ContextTypeRef("pack-connection")):
        if child.name == "partitioning":
            from dryv.engine.modules.generation.migrations.partition_context import (
                table_partition_context,
            )

            from .storage_snapshots import request_storage_snapshot

            assert store_name is not None
            snapshot = request_storage_snapshot(session.ir, store_name)
            fields.append(
                ProjectedField(
                    "partitioning",
                    project_partitioning(
                        [
                            table_partition_context(table)
                            for table in snapshot.tables
                            if table.partitioning is not None
                        ],
                        child,
                    ),
                )
            )
            continue
        if child.name == "extensions":
            fields.append(
                ProjectedField(
                    "extensions",
                    ProjectedCollection(
                        tuple(
                            ProjectedScalar(item)
                            for item in (store.extensions or [] if store is not None else [])
                        )
                    ),
                )
            )
            continue
        if child.name not in values:
            raise ContextProjectionError(
                "context.projection.unsupported", f"unsupported connection field {child.name!r}"
            )
        fields.append(ProjectedField(child.name, ProjectedScalar(values[child.name])))
    return ProjectedObject(tuple(sorted(fields, key=lambda field: field.name)))
