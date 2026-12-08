from __future__ import annotations

from pathlib import PurePosixPath

from dryv.engine.modules.generation.planning.models import PlanningError


def _portable_relative(value: str, *, field: str, allow_dot: bool = False) -> PurePosixPath:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise PlanningError(
            "pack.path.invalid",
            f"{field} must be a project-relative path without traversal",
        )
    if str(path) in {"", "."} and not allow_dot:
        raise PlanningError("pack.path.invalid", f"{field} must name a relative resource")
    return path
