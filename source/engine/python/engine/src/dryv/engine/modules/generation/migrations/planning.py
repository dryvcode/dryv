from __future__ import annotations

from dryv.engine.contracts.generation.migrations import (
    ChangeKind,
    ColumnSnapshot,
    DatabaseObservation,
    ForeignKeySnapshot,
    IndexSnapshot,
    MigrationChange,
    MigrationPlan,
    MigrationPlanRequest,
    MigrationVerification,
    MigrationVerificationInput,
    ObservedTable,
    StorageSnapshot,
    TableSnapshot,
    ViewSnapshot,
)
from dryv.engine.contracts.generation.migrations.checks import CheckSnapshot
from dryv.engine.modules.semantic.schemas import effective_fields
from dryv.engine.modules.semantic.storage_partitioning import (
    PartitionColumn,
    normalize_partitioning,
)

from .checks import normalize_rule
from .comments import comment_drift, plan_comments
from .partition_changes import partition_changes
from .snapshot import content_digest, storage_snapshot


def table_structure(table: TableSnapshot) -> object:
    table = table.model_copy(
        update={
            "checks": [
                check.model_copy(
                    update={
                        "rule": normalize_rule(
                            check.rule,
                            [
                                PartitionColumn(
                                    column.name,
                                    column.type,
                                    column.nullable,
                                    column.generated is not None,
                                )
                                for column in table.columns
                            ],
                        )
                    }
                )
                for check in table.checks
            ]
        }
    )
    return table.model_dump(mode="json", exclude={"schema_ref"})


def observed_structure(table: ObservedTable) -> object:
    normalized = table.model_copy(
        update={
            "checks": [
                check.model_copy(
                    update={
                        "rule": normalize_rule(
                            check.rule,
                            [
                                PartitionColumn(
                                    column.name,
                                    column.type,
                                    column.nullable,
                                    column.generated is not None,
                                )
                                for column in table.columns
                            ],
                        )
                    }
                )
                for check in table.checks
            ]
        }
    )
    if table.partitioning is not None:
        normalized = normalized.model_copy(
            update={
                "partitioning": normalize_partitioning(
                    table.partitioning,
                    [
                        PartitionColumn(
                            column.name, column.type, column.nullable, column.generated is not None
                        )
                        for column in table.columns
                    ],
                )
            }
        )
    return normalized.model_dump(mode="json", exclude={"has_rows", "partition_rows"})


def verify_migration(request: MigrationVerificationInput) -> MigrationVerification:
    expected = {(table.namespace, table.name): table for table in request.expected.tables}
    observed = {(table.namespace, table.name): table for table in request.observation.tables}
    issues = list(request.expected.unsupported) + _additional_drift(
        request.expected, request.observation
    )
    if len(observed) != len(request.observation.tables):
        issues.append("duplicate observed tables")
    for key in sorted(expected.keys() | observed.keys()):
        table = expected.get(key)
        live = observed.get(key)
        if table is None or live is None or table_structure(table) != observed_structure(live):
            issues.append(
                f"database drift at {'.'.join(key)}: observed structure differs from the applied baseline"
            )
    return MigrationVerification(matches=not issues, issues=sorted(issues))


def _view_key(view: ViewSnapshot) -> tuple[str, str]:
    return (view.namespace, view.name)


def _additional_drift(expected: StorageSnapshot, observed: DatabaseObservation) -> list[str]:
    issues = comment_drift(expected, observed)
    desired = {_view_key(view): view for view in expected.views}
    actual = {_view_key(view): view for view in observed.views}
    for key in sorted(desired.keys() | actual.keys()):
        if desired.get(key) != actual.get(key):
            issues.append(
                f"database drift at {'.'.join(key)}: view differs from the applied baseline"
            )
    for extension in sorted(set(expected.extensions) - set(observed.extensions)):
        issues.append(f"database drift: required extension {extension!r} is missing")
    return issues


def plan_migration(request: MigrationPlanRequest) -> MigrationPlan:
    if request.before.store != request.store:
        raise ValueError("migration baseline belongs to another store")
    after = storage_snapshot(request.target, request.store)
    issues = (
        list(request.before.unsupported)
        + list(after.unsupported)
        + _additional_drift(request.before, request.observation)
    )
    before_tables = {(table.namespace, table.name): table for table in request.before.tables}
    observed = {(table.namespace, table.name): table for table in request.observation.tables}
    if len(observed) != len(request.observation.tables):
        issues.append("observation contains duplicate tables")
    for key in sorted(before_tables.keys() | observed.keys()):
        before = before_tables.get(key)
        live = observed.get(key)
        if before is None or live is None or table_structure(before) != observed_structure(live):
            issues.append(
                f"database drift at {'.'.join(key)}: observed structure differs from the applied baseline; reconcile before planning"
            )
    changes: list[MigrationChange] = []
    previous = {table.schema_ref: table for table in request.before.tables}
    desired = {table.schema_ref: table for table in after.tables}

    def add(
        kind: ChangeKind,
        table: TableSnapshot,
        *,
        identity: str = "",
        previous_name: str | None = None,
        intervention: bool = False,
        reason: str | None = None,
        column: ColumnSnapshot | None = None,
        index: IndexSnapshot | None = None,
        foreign_key: ForeignKeySnapshot | None = None,
        check: CheckSnapshot | None = None,
    ) -> None:
        changes.append(
            MigrationChange(
                id=content_digest({"kind": kind, "schema": table.schema_ref, "identity": identity})[
                    7:31
                ],
                kind=kind,
                previous_name=previous_name,
                namespace=table.namespace,
                table=table.name,
                definition=table,
                column=column,
                index=index,
                foreign_key=foreign_key,
                check=check,
                intervention_required=intervention,
                reason=reason,
            )
        )

    for ref in sorted(previous.keys() | desired.keys()):
        old = previous.get(ref)
        new = desired.get(ref)
        if new is None:
            assert old is not None
            add(
                "drop-table",
                old,
                intervention=True,
                reason="dropping a table can destroy existing data",
            )
            continue
        if old is None:
            add("create-table", new)
            changes.extend(partition_changes(None, new))
            for check in new.checks:
                add("add-check", new, identity=check.name, check=check)
            for index in new.indexes:
                add("create-index", new, identity=index.name, index=index)
            for foreign_key in new.foreign_keys:
                add("add-foreign-key", new, identity=foreign_key.name, foreign_key=foreign_key)
            continue
        live = observed.get((old.namespace, old.name))
        changes.extend(
            partition_changes(
                old, new, live.has_rows if live else False, live.partition_rows if live else {}
            )
        )
        if (old.namespace, old.name) != (new.namespace, new.name):
            add(
                "rename-table",
                new,
                intervention=True,
                reason=f"explicit rename/copy mapping required from {old.namespace}.{old.name}",
            )
        old_columns = {column.name: column for column in old.columns}
        new_columns = {column.name: column for column in new.columns}
        live = observed.get((old.namespace, old.name))
        # A declaration can survive several releases. Consume it only while the
        # source still exists and the replacement does not. Never infer a rename.
        mappings: dict[str, str] = {}
        for name, field in effective_fields(
            request.target, new.schema_ref.removeprefix("#/schemas/")
        ):
            source = field.renamed_from
            if source is None or name not in new_columns:
                continue
            if source not in old_columns and name in old_columns:
                continue
            if (
                source not in old_columns
                or source in new_columns
                or name in old_columns
                or source in mappings
                or old_columns[source].model_copy(update={"name": name}) != new_columns[name]
            ):
                issues.append(
                    f"{new.schema_ref}: unsafe rename {source} to {name}; review a unique source and migrate type changes separately"
                )
                continue
            mappings[source] = name
        for source, name in sorted(mappings.items()):
            add(
                "rename-column",
                new,
                identity=f"{source}->{name}",
                previous_name=source,
                column=new_columns[name],
            )
            old_columns.pop(source)
            old_columns[name] = new_columns[name]
        for name in sorted(old_columns.keys() | new_columns.keys()):
            before_column = old_columns.get(name)
            after_column = new_columns.get(name)
            if after_column is None:
                add(
                    "drop-column",
                    new,
                    identity=name,
                    intervention=True,
                    reason=f"dropping {name} can destroy data; a rename requires explicit mapping",
                    column=before_column,
                )
            elif before_column is None:
                required = (
                    not after_column.nullable
                    and after_column.generated is None
                    and not after_column.has_default
                    and live is not None
                    and live.has_rows
                )
                add(
                    "add-column",
                    new,
                    identity=name,
                    intervention=required,
                    reason="backfill existing rows before enforcing a required column"
                    if required
                    else None,
                    column=after_column,
                )
            elif before_column != after_column:
                add(
                    "alter-column",
                    new,
                    identity=name,
                    intervention=True,
                    reason="type/default/nullability change requires an explicit reviewed conversion and verification",
                    column=after_column,
                )
        if old.primary_key != new.primary_key:
            add(
                "change-primary-key",
                new,
                intervention=True,
                reason="primary key changes require explicit dependent-reference handling",
            )
        old_checks = {item.name: item for item in old.checks}
        new_checks = {item.name: item for item in new.checks}
        for check_name in sorted(old_checks.keys() | new_checks.keys()):
            old_check, new_check = old_checks.get(check_name), new_checks.get(check_name)
            if old_check != new_check:
                if old_check is not None:
                    add(
                        "drop-check",
                        new,
                        identity=content_digest(
                            [
                                check_name,
                                old_check.model_dump(mode="json"),
                                new_check.model_dump(mode="json") if new_check else None,
                            ]
                        ),
                        check=old_check,
                        intervention=True,
                        reason=f"review removal or replacement of check {check_name}",
                    )
                if new_check is not None:
                    add("add-check", new, identity=check_name, check=new_check)
        old_indexes = {item.name: item for item in old.indexes}
        new_indexes = {item.name: item for item in new.indexes}
        for index_name in sorted(old_indexes.keys() | new_indexes.keys()):
            old_index = old_indexes.get(index_name)
            new_index = new_indexes.get(index_name)
            if old_index != new_index:
                if old_index is not None:
                    add(
                        "drop-index",
                        new,
                        identity=index_name,
                        intervention=True,
                        reason=f"review removal or replacement of {index_name}",
                        index=old_index,
                    )
                if new_index is not None:
                    add("create-index", new, identity=index_name, index=new_index)
        old_keys = {item.name: item for item in old.foreign_keys}
        new_keys = {item.name: item for item in new.foreign_keys}
        for key_name in sorted(old_keys.keys() | new_keys.keys()):
            old_key = old_keys.get(key_name)
            new_key = new_keys.get(key_name)
            if old_key != new_key:
                if old_key is not None:
                    add(
                        "drop-foreign-key",
                        new,
                        identity=key_name,
                        intervention=True,
                        reason=f"review removal or replacement of {key_name}",
                        foreign_key=old_key,
                    )
                if new_key is not None:
                    add("add-foreign-key", new, identity=key_name, foreign_key=new_key)
    before_views = {_view_key(view): view for view in request.before.views}
    after_views = {_view_key(view): view for view in after.views}
    replaced_tables = {
        (change.namespace, change.table)
        for change in changes
        if change.kind
        in {"alter-column", "drop-column", "drop-table", "rename-column", "rename-table"}
    }
    for key in sorted(before_views.keys() | after_views.keys()):
        old_view = before_views.get(key)
        new_view = after_views.get(key)
        if old_view == new_view and (
            old_view is None
            or (old_view.source_namespace, old_view.source_table) not in replaced_tables
        ):
            continue
        view_changes: tuple[tuple[ChangeKind, ViewSnapshot | None], ...] = (
            ("drop-view", old_view),
            ("create-view", new_view),
        )
        for kind, view in view_changes:
            if view is not None:
                changes.append(
                    MigrationChange(
                        id=content_digest({"kind": kind, "namespace": key[0], "name": key[1]})[
                            7:31
                        ],
                        kind=kind,
                        namespace=key[0],
                        table=key[1],
                        view=view,
                    )
                )
    for extension in sorted(set(after.extensions) - set(request.observation.extensions)):
        changes.append(
            MigrationChange(
                id=content_digest({"kind": "create-extension", "extension": extension})[7:31],
                kind="create-extension",
                namespace="public",
                table=extension,
                extension=extension,
            )
        )
    after, comment_changes = plan_comments(request.before, after, changes)
    changes.extend(comment_changes)
    order = {
        "set-comment": 8,
        "drop-check": 1,
        "add-check": 4,
        "create-extension": -2,
        "drop-view": -1,
        "create-view": 7,
        "create-table": 0,
        "create-partition": 3,
        "rename-table": 1,
        "rename-column": 2,
        "add-column": 2,
        "alter-column": 3,
        "drop-foreign-key": 1,
        "drop-index": 1,
        "create-index": 4,
        "add-foreign-key": 5,
    }
    changes.sort(
        key=lambda change: (
            order.get(change.kind, 6),
            change.namespace,
            change.partition_depth,
            change.table,
            change.column is not None and change.column.generated is not None,
            change.id,
        )
    )
    interventions = {item.change_id: item for item in request.interventions}
    if len(interventions) != len(request.interventions) or interventions.keys() - {
        change.id for change in changes
    }:
        issues.append("interventions must uniquely identify changes in this plan")
    for change in changes:
        approval = interventions.get(change.id)
        if approval and approval.generated_drop_check and change.kind != "drop-check":
            issues.append(f"{change.id}: generated approval only applies to drop-check")
    missing = [
        change.id
        for change in changes
        if change.intervention_required and change.id not in interventions
    ]
    issues.extend(
        f"change {identity} requires an explicit SQL intervention and verification"
        for identity in missing
    )
    identity = content_digest(
        {
            "store": request.store,
            "database": request.observation.database,
            "before": request.before.model_dump(mode="json"),
            "after": after.model_dump(mode="json"),
            "changes": [change.model_dump(mode="json") for change in changes],
            "interventions": [item.model_dump(mode="json") for item in request.interventions],
        }
    )
    return MigrationPlan(
        id=identity,
        store=request.store,
        database=request.observation.database,
        before=request.before,
        after=after,
        changes=changes,
        interventions=request.interventions,
        issues=sorted(set(issues)),
        ready=not issues,
    )
