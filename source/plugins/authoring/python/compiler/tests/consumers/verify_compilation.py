#!/usr/bin/env python3
"""Verify public consumers through actual project-Python capture and serialization and Engine validation."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path
from typing import Literal, TypedDict, cast

from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_document
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation import validate_runtime_ir

ROOT = Path(__file__).resolve().parent
REPO = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
)


class Capability(TypedDict):
    id: str
    section: int
    example: str
    authoring: str
    compilation: str
    diagnostic: str | None


class Section(TypedDict):
    order: int
    name: str
    review: str


class Checklist(TypedDict):
    capabilities: list[Capability]
    sections: list[Section]


class Result(TypedDict):
    example: str
    entrypoint: str
    status: Literal["passing", "failing"]
    stage: Literal["capture", "lowering", "serialization", "validation", "complete"]
    diagnostic: str | None
    declarations: int
    document_sha256: str | None


class Report(TypedDict):
    scope: str
    interpreter: str
    inputs_sha256: str
    results: list[Result]


def inputs_digest() -> str:
    files: set[Path] = set()
    for directory in (
        REPO / "source/plugins/authoring/python/author/src",
        REPO / "source/plugins/authoring/python/compiler/src",
        ROOT / "capability_examples",
        ROOT / "collaboration",
        ROOT / "coordinated",
    ):
        files.update(directory.rglob("*.py"))
    files.add(Path(__file__).resolve())
    files.update(ROOT.glob("*_author.py"))
    files.update((ROOT / "author.py", ROOT / "coordinated_reporting.py"))
    files.add(REPO / "source/plugins/authoring/python/compiler/tests/fixtures/catalog_app.py")
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.relative_to(REPO).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def standalone_examples() -> set[str]:
    examples: set[str] = set()
    for path in (ROOT / "capability_examples").glob("*.py"):
        if path.name.startswith("_"):
            continue
        tree = ast.parse(path.read_text())
        if any(
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id in {"app", "project"}
                for target in node.targets
            )
            for node in tree.body
        ):
            examples.add(path.relative_to(ROOT).as_posix())
    examples.add("coordinated/reporting.py")
    return examples


def entrypoint(example: str) -> Path:
    if example == "coordinated/author.py":
        return ROOT / "coordinated_author.py"
    if example == "coordinated/reporting.py":
        return ROOT / "coordinated_reporting.py"
    wrapper = ROOT / (Path(example).stem + "_author.py")
    return wrapper if wrapper.is_file() else (ROOT / example).resolve()


def verify(example: str, python: str) -> Result:
    path = entrypoint(example)
    result = Result(
        example=example,
        entrypoint=path.relative_to(REPO).as_posix(),
        status="failing",
        stage="capture",
        diagnostic=None,
        declarations=0,
        document_sha256=None,
    )
    try:
        captured = capture_author_entrypoint(str(path), python_executable=python)
        result["declarations"] = len(captured.state.declarations)
        result["stage"] = "lowering"
        document = compile_document(captured.state)
        result["stage"] = "serialization"
        serialized = json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False)
        result["document_sha256"] = hashlib.sha256(serialized.encode()).hexdigest()
        result["stage"] = "validation"
        validation = validate_runtime_ir(DryvIR.model_validate_json(serialized))
        if not validation.valid:
            raise ValueError(
                " | ".join(
                    f"{item.code} at {item.path}: {item.message}"
                    for item in validation.diagnostics
                    if item.severity == "error"
                )
            )
        result["stage"], result["status"] = "complete", "passing"
    except Exception as exc:
        result["diagnostic"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python", default=sys.executable, help="Project interpreter with dryv.author installed"
    )
    parser.add_argument("--write-ledger", action="store_true")
    parser.add_argument("--report", type=Path, default=ROOT / "compilation_results.json")
    args = parser.parse_args()
    project_python = str(Path(args.python).expanduser().absolute())
    path = ROOT / "authoring_checklist.json"
    data = cast(Checklist, json.loads(path.read_text()))
    if any(row["authoring"] != "passing" for row in data["capabilities"]):
        raise SystemExit("Complete the authoring pass before compilation")
    sections = {
        row["example"]: min(
            item["section"] for item in data["capabilities"] if item["example"] == row["example"]
        )
        for row in data["capabilities"]
    }
    examples = set(sections) | standalone_examples()
    results: list[Result] = []
    for example in sorted(examples, key=lambda name: (sections.get(name, 12), name)):
        result = verify(example, project_python)
        results.append(result)
        print(f"{result['status']}: {example} ({result['stage']})", flush=True)
        if result["diagnostic"]:
            print(result["diagnostic"], flush=True)
    report = Report(
        scope="Actual project-interpreter capture, snapshot decode, resolution, lowering, JSON serialization and Engine Runtime IR validation.",
        interpreter=project_python,
        inputs_sha256=inputs_digest(),
        results=results,
    )
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    if args.write_ledger:
        by_example = {row["example"]: row for row in results}
        for row in data["capabilities"]:
            outcome = by_example[row["example"]]
            row["compilation"] = outcome["status"]
            row["diagnostic"] = outcome["diagnostic"]
        for section in data["sections"]:
            section_failed = any(
                row["compilation"] != "passing"
                for row in data["capabilities"]
                if row["section"] == section["order"]
            )
            section["review"] = (
                "authoring passing; compilation failing"
                if section_failed
                else "authoring and subprocess compilation passing"
            )
        path.write_text(json.dumps(data, indent=2) + "\n")
    failures_count = sum(row["status"] == "failing" for row in results)
    print(f"{len(results) - failures_count} passing; {failures_count} failing", flush=True)
    return int(failures_count != 0)


if __name__ == "__main__":
    raise SystemExit(main())
