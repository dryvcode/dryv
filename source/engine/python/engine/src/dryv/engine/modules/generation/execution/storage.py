"""Engine-owned durable ledger layout, lowered through ordinary migration contracts."""

from __future__ import annotations

from dryv.engine.contracts.generation.migrations import ColumnSnapshot, IndexSnapshot, TableSnapshot
from dryv.engine.contracts.semantic import DryvIR

PARTICIPANT_TABLES = ("outbox", "receipts")
COORDINATOR_TABLES = (
    "plans",
    "inbox",
    "jobs",
    "runs",
    "tokens",
    "forks",
    "waits",
    "actions",
    "recoveries",
)


def execution_tables(ir: DryvIR, store: str) -> list[TableSnapshot]:
    declaration = ir.stores[store].execution
    if declaration is None:
        return []
    coordinator = any(
        app.execution is not None and app.execution.store.ref == f"#/stores/{store}"
        for app in ir.applications.values()
    )
    names = (*PARTICIPANT_TABLES, *(COORDINATOR_TABLES if coordinator else ()))
    return [
        TableSnapshot(
            schema_ref=f"#/execution/{store}/{name}",
            namespace=declaration.namespace,
            name=name,
            columns=[
                ColumnSnapshot(name="application", type="text"),
                ColumnSnapshot(name="scope", type="text", nullable=True),
                ColumnSnapshot(name="target", type="text", nullable=True),
                ColumnSnapshot(name="id", type="text"),
                ColumnSnapshot(name="payload", type="jsonb"),
                ColumnSnapshot(name="status", type="text"),
                ColumnSnapshot(name="version", type="bigint"),
                ColumnSnapshot(name="due", type="timestamptz"),
                ColumnSnapshot(name="lease", type="text", nullable=True),
                ColumnSnapshot(name="lease_until", type="timestamptz", nullable=True),
                ColumnSnapshot(name="created", type="timestamptz"),
                ColumnSnapshot(name="updated", type="timestamptz"),
            ],
            primary_key=["application", "id"],
            indexes=[
                IndexSnapshot(
                    name=f"dryv_execution_{name}_due", columns=["application", "status", "due"]
                ),
                IndexSnapshot(
                    name=f"dryv_execution_{name}_scope", columns=["application", "scope", "status"]
                ),
                IndexSnapshot(
                    name=f"dryv_execution_{name}_target",
                    columns=["application", "target", "created"],
                ),
            ],
        )
        for name in names
    ]
