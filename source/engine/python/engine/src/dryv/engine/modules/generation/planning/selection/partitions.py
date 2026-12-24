from __future__ import annotations

from collections import defaultdict

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.contracts.generation.packs import Selection
from dryv.engine.modules.generation.planning.models import (
    PartitionAxis,
    PlanningError,
    SelectionPartition,
    SubjectIdentity,
)

from .index import SemanticIndexes
from .matching import matched_subjects


def plan_selection_partitions(
    selection_key: str,
    selection: Selection,
    indexes: SemanticIndexes,
    diagnostics: list[Diagnostic] | None = None,
) -> tuple[SelectionPartition, ...]:
    """Partition matched subjects by scope.

    ``collects.feature`` skips group-owned subjects (no feature) and records an info
    diagnostic for each, so the trace explains why they are absent.
    """
    candidates = indexes.selection.for_subject(selection.subject)
    matches = matched_subjects(selection, candidates)

    if selection.scope == "each":
        axis = PartitionAxis(kind="subject", subject=selection.subject)
        return tuple(
            SelectionPartition(
                selection_key=selection_key,
                subject=selection.subject,
                scope=selection.scope,
                axis=axis,
                key=item.identity.stable_id,
                represented_subjects=(item.identity,),
            )
            for item in matches
        )

    if selection.scope == "all":
        return (
            SelectionPartition(
                selection_key=selection_key,
                subject=selection.subject,
                scope=selection.scope,
                axis=PartitionAxis(kind="all"),
                key=selection_key,
                represented_subjects=tuple(item.identity for item in matches),
            ),
        )

    grouped: dict[str, list[SubjectIdentity]] = defaultdict(list)
    if selection.scope == "collects.feature":
        for item in matches:
            owner = indexes.ownership.feature_for(item.identity)
            if owner is None:
                if diagnostics is not None:
                    diagnostics.append(
                        Diagnostic(
                            severity="info",
                            code="planner.partition.feature_owner_absent",
                            message=(
                                f"selection {selection_key!r} uses collects.feature; "
                                f"{item.identity.stable_id!r} is owned by its group, not a "
                                "feature, and is skipped"
                            ),
                            source="planner",
                        )
                    )
                continue
            grouped[owner].append(item.identity)
        axis = PartitionAxis(kind="feature")
    elif selection.scope == "collects.scope":
        for item in matches:
            scope = indexes.ownership.scope_for(item.identity)
            if scope is not None:
                grouped[scope].append(item.identity)
            elif diagnostics is not None:
                diagnostics.append(
                    Diagnostic(
                        severity="info",
                        code="planner.partition.scope_owner_absent",
                        source="planner",
                        message=f"{item.identity.stable_id!r} has no named module scope and is skipped by {selection_key!r}",
                    )
                )
        axis = PartitionAxis(kind="scope")
    elif selection.scope == "collects.group":
        for item in matches:
            owner = indexes.ownership.group_for(item.identity)
            if owner is None:
                raise PlanningError(
                    "planner.partition.group_owner_missing",
                    (
                        f"selection {selection_key!r} uses collects.group but "
                        f"{item.identity.stable_id!r} has no canonical owning group"
                    ),
                )
            grouped[owner].append(item.identity)
        axis = PartitionAxis(kind="group")
    else:
        raise PlanningError(
            "planner.partition.scope_unsupported",
            f"selection {selection_key!r} uses unsupported scope {selection.scope!r}",
        )

    return tuple(
        SelectionPartition(
            selection_key=selection_key,
            subject=selection.subject,
            scope=selection.scope,
            axis=axis,
            key=key,
            represented_subjects=tuple(sorted(values, key=lambda item: item.sort_key)),
        )
        for key, values in sorted(grouped.items())
    )
