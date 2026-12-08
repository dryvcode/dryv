from __future__ import annotations

from collections.abc import Sequence

from dryv.engine.contracts.semantic import Dependency, DependencyReason, Reference


def _append_refs(
    dependencies: list[Dependency],
    source: str,
    references: Sequence[Reference],
    reason: DependencyReason,
) -> None:
    for reference in references:
        dependencies.append(Dependency(source=source, target=reference.ref, reason=reason))
