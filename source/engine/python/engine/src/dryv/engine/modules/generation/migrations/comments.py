"""Explicitly managed descriptions, separate from structural database changes."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations import (
    DatabaseObservation,
    MigrationChange,
    StorageComment,
    StorageSnapshot,
)


def comment_key(comment: StorageComment) -> tuple[str, str, str, str]:
    return (comment.kind, comment.namespace, comment.table or "", comment.name or "")


def comment_drift(expected: StorageSnapshot, observed: DatabaseObservation) -> list[str]:
    actual = {comment_key(item): item.description for item in observed.comments}
    issues = []
    if len(actual) != len(observed.comments):
        issues.append("duplicate observed comments")
    for item in expected.comments:
        if actual.get(comment_key(item)) != item.description:
            issues.append(
                f"database drift at {comment_key(item)}: description differs from the applied baseline"
            )
    return issues


def plan_comments(
    before: StorageSnapshot, after: StorageSnapshot, structural_changes: list[MigrationChange]
) -> tuple[StorageSnapshot, list[MigrationChange]]:
    from .snapshot import content_digest

    previous = {comment_key(item): item for item in before.comments}
    desired = {comment_key(item): item for item in after.comments}
    tables = {(table.namespace, table.name): table for table in after.tables}
    for key, old in previous.items():
        if key in desired:
            continue
        table = tables.get((old.namespace, old.table or ""))
        exists = (
            old.kind == "namespace"
            or (
                old.kind == "index"
                and any(
                    target.namespace == old.namespace
                    and any(index.name == old.name for index in target.indexes)
                    for target in after.tables
                )
            )
            or (
                table is not None
                and (
                    old.kind == "table"
                    or (
                        old.kind == "column"
                        and any(column.name == old.name for column in table.columns)
                    )
                    or (
                        old.kind == "constraint"
                        and (
                            any(foreign.name == old.name for foreign in table.foreign_keys)
                            or any(check.name == old.name for check in table.checks)
                        )
                    )
                )
            )
        )
        if exists:
            desired[key] = old.model_copy(update={"description": None})
    changes = []
    for key, item in sorted(desired.items()):
        prior = previous.get(key)
        recreated = any(
            change.namespace == item.namespace
            and (
                (change.kind == "create-table" and change.table == item.table)
                or (
                    change.kind == "add-column"
                    and change.table == item.table
                    and change.column is not None
                    and change.column.name == item.name
                    and item.kind == "column"
                )
                or (
                    change.kind == "create-index"
                    and change.index is not None
                    and change.index.name == item.name
                    and item.kind == "index"
                )
                or (
                    change.kind == "add-check"
                    and change.table == item.table
                    and change.check is not None
                    and change.check.name == item.name
                    and item.kind == "constraint"
                )
                or (
                    change.kind == "add-foreign-key"
                    and change.table == item.table
                    and change.foreign_key is not None
                    and change.foreign_key.name == item.name
                    and item.kind == "constraint"
                )
            )
            for change in structural_changes
        )
        if (None if prior is None else prior.description) != item.description or (
            recreated and item.description is not None
        ):
            changes.append(
                MigrationChange(
                    id=content_digest({"kind": "set-comment", "target": key})[7:31],
                    kind="set-comment",
                    namespace=item.namespace,
                    table=item.table or item.name or item.namespace,
                    comment=item,
                )
            )
    return after.model_copy(
        update={"comments": [item for _, item in sorted(desired.items())]}
    ), changes
