from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from dryv.compiler.compatibility import AuthorCompatibilityError, validate_author_details

from .project import ProjectPythonError, inspect_project_python


class EnvironmentStatus(StrEnum):
    READY = "READY"
    RUNTIME_MISSING = "RUNTIME_MISSING"
    RUNTIME_INCOMPATIBLE = "RUNTIME_INCOMPATIBLE"
    SDK_MISSING = "SDK_MISSING"
    SDK_INCOMPATIBLE = "SDK_INCOMPATIBLE"
    ENTRYPOINT_MISSING = "ENTRYPOINT_MISSING"


@dataclass(frozen=True, slots=True)
class PythonEnvironmentReport:
    status: EnvironmentStatus
    python_executable: str
    python_version: str
    project_root: str
    entrypoint: str
    virtual_environment: str | None
    author_version: str
    author_representation: str
    message: str | None = None


def _empty_report(
    status: EnvironmentStatus,
    entrypoint: Path,
    *,
    message: str,
) -> PythonEnvironmentReport:
    return PythonEnvironmentReport(
        status=status,
        python_executable="",
        python_version="",
        project_root=str(entrypoint.parent),
        entrypoint=str(entrypoint),
        virtual_environment=None,
        author_version="",
        author_representation="",
        message=message,
    )


def inspect_python_environment(entrypoint: str) -> PythonEnvironmentReport:
    resolved = Path(entrypoint).expanduser().resolve()
    if not resolved.is_file():
        return _empty_report(
            EnvironmentStatus.ENTRYPOINT_MISSING,
            resolved,
            message=f"authoring entrypoint does not exist: {resolved}",
        )

    try:
        facts = inspect_project_python(str(resolved))
    except ProjectPythonError as exc:
        error_message = str(exc)
        status = (
            EnvironmentStatus.SDK_MISSING
            if "dryv.author" in error_message or "dryv-author" in error_message
            else EnvironmentStatus.RUNTIME_MISSING
        )
        return _empty_report(status, resolved, message=error_message)

    python_version = str(facts["pythonVersion"] or "")
    try:
        major, minor, *_ = (int(part) for part in python_version.split("."))
    except (TypeError, ValueError):
        return _empty_report(
            EnvironmentStatus.RUNTIME_INCOMPATIBLE,
            resolved,
            message=f"project Python reported invalid version {python_version!r}",
        )
    if (major, minor) < (3, 11):
        return PythonEnvironmentReport(
            status=EnvironmentStatus.RUNTIME_INCOMPATIBLE,
            python_executable=str(facts["pythonExecutable"] or ""),
            python_version=python_version,
            project_root=str(facts["projectRoot"] or resolved.parent),
            entrypoint=str(resolved),
            virtual_environment=(
                str(facts["virtualEnvironment"])
                if facts["virtualEnvironment"] is not None
                else None
            ),
            author_version=str(facts["authorVersion"] or ""),
            author_representation=str(facts["authorRepresentation"] or ""),
            message="dryv-py requires Python 3.11 or newer",
        )

    author_version = str(facts["authorVersion"] or "")
    representation = str(facts["authorRepresentation"] or "")
    compatibility_message: str | None
    try:
        validate_author_details(author_version, representation)
    except AuthorCompatibilityError as exc:
        status = EnvironmentStatus.SDK_INCOMPATIBLE
        compatibility_message = str(exc)
    else:
        status = EnvironmentStatus.READY
        compatibility_message = None

    return PythonEnvironmentReport(
        status=status,
        python_executable=str(facts["pythonExecutable"] or ""),
        python_version=python_version,
        project_root=str(facts["projectRoot"] or resolved.parent),
        entrypoint=str(resolved),
        virtual_environment=(
            str(facts["virtualEnvironment"]) if facts["virtualEnvironment"] is not None else None
        ),
        author_version=author_version,
        author_representation=representation,
        message=compatibility_message,
    )
