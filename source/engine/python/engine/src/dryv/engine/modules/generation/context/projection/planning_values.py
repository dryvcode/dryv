from __future__ import annotations

import posixpath
from functools import lru_cache
from pathlib import PurePosixPath

from dryv.engine.contracts.generation.usage.build import ImportAddressing
from dryv.engine.modules.generation.planning.graph.lookup import artifact_by_identity
from dryv.engine.modules.generation.planning.models import (
    FileIdentity,
    GeneratedDependency,
    PlannedFileArtifact,
    PlannedSymbol,
    RepresentationKey,
)

from .models import ProjectedField, ProjectedObject
from .session import ProjectionSession
from .session_error import ContextProjectionError


def _object(fields: list[ProjectedField]) -> ProjectedObject:
    return ProjectedObject(tuple(sorted(fields, key=lambda item: item.name)))


def _primary_symbol(symbols: tuple[PlannedSymbol, ...]) -> str | None:
    item = next((symbol for symbol in symbols if symbol.key is None), None)
    return item.value if item is not None else None


def _named_symbol(symbols: tuple[PlannedSymbol, ...], key: str) -> str | None:
    item = next((symbol for symbol in symbols if symbol.key == key), None)
    return item.value if item is not None else None


def _artifact(
    session: ProjectionSession,
    identity: FileIdentity,
) -> PlannedFileArtifact:
    artifact = artifact_by_identity(session.plan, identity)
    if artifact is None:
        raise ContextProjectionError(
            "context.projection.planned_artifact_missing",
            f"planned file {identity.stable_id!r} is unavailable",
        )
    return artifact


@lru_cache(maxsize=65536)
def _relative_path(current: str, target: str) -> str:
    directory = str(PurePosixPath(current).parent)
    start = "." if directory == "." else directory
    if not target.startswith("/") and not start.startswith("/"):
        # posixpath.relpath resolves relative paths against the working directory, a system call per path.
        # Rooting both at "/" gives the same answer for workspace paths without it.
        target, start = f"/{target}", f"/{start}"
    return posixpath.relpath(target, start=start)


def _contains_path(root: PurePosixPath, target: PurePosixPath) -> bool:
    return target == root or root in target.parents


def _prefixed_path(prefix: str, value: str, separator: str = "/") -> str:
    if prefix.endswith((separator, "/", ".")):
        return f"{prefix}{value}"
    return f"{prefix}{separator}{value}"


@lru_cache(maxsize=65536)
def _within(base: PurePosixPath, path: str) -> str:
    target = PurePosixPath(path)
    if not _contains_path(base, target):
        raise ContextProjectionError(
            "context.projection.import_root_unreachable",
            f"planned file {path!r} is outside destination import root {str(base)!r}",
        )
    relative = str(target.relative_to(base))
    return "" if relative == "." else relative


def _address(addressing: ImportAddressing, base: PurePosixPath, path: str) -> tuple[str, str]:
    """(path from the import root, prefixed address) for one planned file."""
    import_root = _within(base, path)
    shaped = import_root
    if addressing.extension == "strip":
        shaped = str(PurePosixPath(shaped).with_suffix(""))
    shaped = shaped.replace("/", addressing.separator)
    return import_root, _prefixed_path(addressing.prefix, shaped, addressing.separator)


def _address_directory(addressing: ImportAddressing, base: PurePosixPath, directory: str) -> str:
    """The prefixed address of a directory, ending in the separator, for static imports."""
    relative = _within(base, directory)
    if relative == "":
        return addressing.prefix
    shaped = relative.replace("/", addressing.separator)
    return _prefixed_path(addressing.prefix, shaped, addressing.separator) + addressing.separator


# Context field names of the closed capability slots.
_SLOT_FIELDS = {
    "schema_types": "schema.types",
    "schema_validation": "schema.validation",
    "schema_persistence": "schema.persistence",
    "schema_examples": "schema.examples",
    "property_enum_types": "property.enum.types",
    "property_types": "property.types",
    "operation_client": "operation.client",
    "operation_server": "operation.server",
    "operation_implementation": "operation.implementation",
    "operation_usecase": "operation.usecase",
    "module_provider": "module.provider",
}


def _distinct_producers(
    dependencies: tuple[GeneratedDependency, ...],
) -> tuple[GeneratedDependency, ...]:
    """One entry per producer: a file reached through several subjects imports it once."""

    unique: dict[RepresentationKey, GeneratedDependency] = {}
    for dependency in dependencies:
        unique.setdefault(dependency.producer, dependency)
    return tuple(unique.values())


def _distinct_import_targets(
    dependencies: tuple[GeneratedDependency, ...],
) -> tuple[GeneratedDependency, ...]:
    """One entry per import target: templates should not dedupe repeated symbols."""

    unique: dict[tuple[str, str | None, str | None], GeneratedDependency] = {}
    for dependency in dependencies:
        key = (
            dependency.producer_file.stable_id,
            dependency.slot,
            _primary_symbol(dependency.producer_symbols),
        )
        unique.setdefault(key, dependency)
    return tuple(unique.values())
