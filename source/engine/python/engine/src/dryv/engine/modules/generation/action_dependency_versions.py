from __future__ import annotations

from dryv.engine.contracts.generation.actions import ANY_VERSION


def merge_dependency_version(previous: str | None, version: str) -> str | None:
    """Let the unconstrained version yield without interpreting other ranges."""
    if previous is None or previous in (version, ANY_VERSION):
        return version
    if version == ANY_VERSION:
        return previous
    return None
