"""Conformance cases: language-neutral inputs and expected results shared by every Engine implementation.

The format is described in `source/engine/conformance/README.md`. This module reads a case, builds its virtual
workspace, runs the Engine and reduces each result to the comparable form stored in `expected.json`.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import Field

from dryv.engine.contracts.engine import (
    Diagnostic,
    EngineProject,
    PlanRequest,
    TextFile,
    ValidateRequest,
    VirtualFile,
    VirtualWorkspace,
)
from dryv.engine.contracts.semantic.common import ContractModel
from dryv.engine.runtime import create_engine
from tests.support.paths import REPOSITORY_ROOT

CONFORMANCE_ROOT = REPOSITORY_ROOT / "source" / "engine" / "conformance"
CASES_ROOT = CONFORMANCE_ROOT / "cases"
CASE_VERSION = "dryv.conformance/v1alpha1"
_SKIPPED_DIRECTORIES = frozenset({".git", ".dryv", "node_modules", "generated", "__pycache__"})


class Mount(ContractModel):
    """Files copied into the case workspace. The first mount to provide a path wins."""

    source: str = Field(min_length=1, validation_alias="from", serialization_alias="from")
    target: str = Field(validation_alias="to", serialization_alias="to")
    exclude: list[str] = Field(default_factory=list)


class CaseFile(ContractModel):
    version: Literal["dryv.conformance/v1alpha1"]
    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    entrypoint: str = Field(min_length=1)
    mounts: list[Mount] = Field(min_length=1)


class DiagnosticSummary(ContractModel):
    severity: str
    code: str
    source: str


class ValidateExpectation(ContractModel):
    valid: bool
    diagnostics: list[DiagnosticSummary]


class PlanExpectation(ContractModel):
    success: bool
    diagnostics: list[DiagnosticSummary]
    artifact_count: int = Field(
        validation_alias="artifactCount", serialization_alias="artifactCount"
    )
    artifact_paths: list[str] = Field(
        validation_alias="artifactPaths", serialization_alias="artifactPaths"
    )
    digest: str | None


class Expected(ContractModel):
    validate_result: ValidateExpectation = Field(
        validation_alias="validate", serialization_alias="validate"
    )
    plan: PlanExpectation


def case_directories() -> list[Path]:
    return sorted(path.parent for path in CASES_ROOT.glob("*/case.json"))


def read_case(directory: Path) -> CaseFile:
    return CaseFile.model_validate_json((directory / "case.json").read_text(encoding="utf-8"))


def _resolve(directory: Path, reference: str) -> Path:
    root, _, relative = reference.partition(":")
    if root == "repo":
        return REPOSITORY_ROOT / relative
    if root == "case":
        return directory / relative
    raise ValueError(f"mount source {reference!r} must start with 'repo:' or 'case:'")


def _files_under(base: Path) -> list[Path]:
    if base.is_file():
        return [base]
    return sorted(
        path
        for path in base.rglob("*")
        if path.is_file() and not _SKIPPED_DIRECTORIES.intersection(path.relative_to(base).parts)
    )


def build_project(directory: Path, case: CaseFile) -> EngineProject:
    files: dict[str, VirtualFile] = {}
    for mount in case.mounts:
        base = _resolve(directory, mount.source)
        if not base.exists():
            raise FileNotFoundError(f"mount source {mount.source!r} does not exist")
        for path in _files_under(base):
            relative = "" if base.is_file() else path.relative_to(base).as_posix()
            if any(fnmatch.fnmatchcase(relative, pattern) for pattern in mount.exclude):
                continue
            logical = "/".join(part for part in (mount.target, relative) if part)
            if logical in files:
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue  # binary files take no part in validation or planning
            files[logical] = TextFile(path=logical, content=content)
    return EngineProject(
        entrypoint=case.entrypoint,
        workspace=VirtualWorkspace(files=[files[key] for key in sorted(files)]),
    )


def _summaries(diagnostics: list[Diagnostic]) -> list[DiagnosticSummary]:
    items = [
        DiagnosticSummary(severity=item.severity, code=item.code, source=item.source)
        for item in diagnostics
    ]
    return sorted(items, key=lambda item: (item.code, item.severity, item.source))


def canonical_digest(value: object) -> str:
    """sha256 of the value as canonical JSON: sorted keys, no spaces, UTF-8, no ASCII escaping."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


async def run_case(directory: Path) -> Expected:
    case = read_case(directory)
    project = build_project(directory, case)
    engine = create_engine()
    validation = await engine.validate(
        ValidateRequest(request_id=f"{case.id}:validate", project=project)
    )
    plan = await engine.plan(PlanRequest(request_id=f"{case.id}:plan", project=project))
    wire = plan.model_dump(mode="json", by_alias=True)
    return Expected(
        validate_result=ValidateExpectation(
            valid=validation.valid, diagnostics=_summaries(validation.diagnostics)
        ),
        plan=PlanExpectation(
            success=plan.success,
            diagnostics=_summaries(plan.diagnostics),
            artifact_count=len(plan.artifacts),
            artifact_paths=sorted(artifact.path for artifact in plan.artifacts),
            digest=canonical_digest(wire["artifacts"]) if plan.success else None,
        ),
    )


def dump_expected(expected: Expected) -> str:
    return json.dumps(expected.model_dump(mode="json", by_alias=True), indent=2) + "\n"
