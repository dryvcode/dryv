"""Deterministic diagnostics across all pack activations."""

from __future__ import annotations

from dryv.engine.contracts.engine import Diagnostic
from dryv.engine.modules.generation.planning.models import PlanningError


def diagnostic_from_error(error: PlanningError) -> Diagnostic:
    return Diagnostic(
        severity="error",
        code=error.code,
        message=str(error),
        source=error.source,
    )


def ordered_diagnostics(values: list[Diagnostic]) -> tuple[Diagnostic, ...]:
    severity_order = {"info": 0, "warning": 1, "error": 2}

    def key(item: Diagnostic) -> tuple[int, str, str, str, str, int, int]:
        location = item.location
        return (
            severity_order[item.severity],
            item.code,
            item.source,
            item.message,
            location.path if location is not None else "",
            location.line if location is not None and location.line is not None else 0,
            location.column if location is not None and location.column is not None else 0,
        )

    unique = {key(item): item for item in values}
    return tuple(unique[item] for item in sorted(unique))
