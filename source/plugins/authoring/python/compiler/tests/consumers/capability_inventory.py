"""Discover maintained public SDK entrypoints without changing source files."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import TypedDict, cast

REPO = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir()
)


@dataclass(frozen=True)
class Entrypoint:
    name: str
    source: str


def public_names(module: ModuleType) -> list[str]:
    value: object = vars(module).get("__all__")
    if not isinstance(value, (list, tuple)):
        raise TypeError("SDK __all__ must be an explicit sequence of public names")
    result: list[str] = []
    for item in cast(list[object] | tuple[object, ...], value):
        if not isinstance(item, str):
            raise TypeError("SDK public names must be strings")
        result.append(item)
    return sorted(set(result))


class BaselineEntry(TypedDict):
    source: str
    capability: str


def python_entrypoints() -> list[Entrypoint]:
    """The pre-rewrite Python SDK is a frozen obligation, not a supported legacy API."""
    path = Path(__file__).with_name("official_entrypoints_baseline.json")
    baseline = cast(dict[str, BaselineEntry], json.loads(path.read_text()))
    return [
        Entrypoint(name, row["source"])
        for name, row in baseline.items()
        if name.startswith("python:")
    ]


class Discovered(TypedDict):
    name: str
    source: str


def typescript_entrypoints() -> list[Entrypoint]:
    script = Path(__file__).with_name("discover_typescript.ts")
    completed = subprocess.run(
        ["bun", str(script)], check=True, capture_output=True, text=True, timeout=60
    )
    # The JSON boundary is validated before it becomes the named inventory contract.
    value: object = json.loads(completed.stdout)
    if not isinstance(value, list):
        raise TypeError("TypeScript discovery must return a list")
    result: list[Entrypoint] = []
    for item in cast(list[object], value):
        if not isinstance(item, dict):
            raise TypeError("TypeScript discovery entry must be an object")
        row = cast(dict[str, object], item)
        if not isinstance(row.get("name"), str) or not isinstance(row.get("source"), str):
            raise TypeError("TypeScript discovery needs name and source strings")
        entry = cast(Discovered, row)
        result.append(Entrypoint(entry["name"], entry["source"]))
    return result


def official_entrypoints() -> list[Entrypoint]:
    return list(
        {
            entry.name: entry
            for entry in (
                *python_entrypoints(),
                *typescript_entrypoints(),
            )
        }.values()
    )


class CapabilityRecord(TypedDict):
    status: str
    evidence: list[str]
    blocker: str | None


class InventoryEntry(TypedDict):
    source: str
    capability: str
    domain: str
    status: str
    prototype: str
    evidence: list[str]


class SemanticCapability(CapabilityRecord):
    owner: str
    canonical: str
    prototype: list[str]
    defaults: str
    typing: str
    checks: str
    examples: list[str]
    variants: list[str]
    covered_variants: list[str]


def audit_catalog(
    entries: Mapping[str, InventoryEntry],
    catalog: Mapping[str, SemanticCapability],
    baseline: Mapping[str, BaselineEntry],
    root: Path,
) -> list[str]:
    """Review may regroup capabilities; it may never erase entrypoint obligations or evidence."""
    problems = [
        f"Missing baseline entrypoint: {name}" for name in sorted(baseline.keys() - entries.keys())
    ]
    found: set[str] = set()
    statuses = {"implemented", "partial", "missing", "contract-blocked"}
    for name, entry in entries.items():
        if entry["capability"] not in catalog:
            problems.append(f"Unmapped entrypoint: {name}")
        if entry["status"] not in statuses:
            problems.append(f"Invalid entrypoint status: {name}")
        if entry["status"] == "implemented" and not entry["evidence"]:
            problems.append(f"Missing entrypoint evidence: {name}")
        for evidence in entry["evidence"]:
            filename, _, test = evidence.partition("::")
            path = root / filename
            if not path.is_file() or (test and f"def {test}(" not in path.read_text()):
                problems.append(f"Missing entrypoint regression evidence: {name}: {evidence}")
    for name, capability in catalog.items():
        variants = capability["variants"]
        if not variants or len(set(variants)) != len(variants) or found.intersection(variants):
            problems.append(f"Missing or duplicate variants: {name}")
        found.update(variants)
        if any(item not in entries or entries[item]["capability"] != name for item in variants):
            problems.append(f"Variant mapping differs: {name}")
        covered = {
            item
            for item in variants
            if item in entries and entries[item]["status"] == "implemented"
        }
        if set(capability["covered_variants"]) != covered:
            problems.append(f"Covered variants differ: {name}")
        if capability["status"] not in statuses:
            problems.append(f"Invalid capability status: {name}")
        if (capability["status"] == "implemented") != (covered == set(variants)):
            problems.append(f"Incomplete capability marked implemented: {name}")
        if not all(
            (
                capability["owner"],
                capability["canonical"],
                capability["defaults"],
                capability["typing"],
                capability["checks"],
            )
        ):
            problems.append(f"Missing review contract: {name}")
        if capability["status"] == "implemented" and not (
            capability["prototype"] and capability["examples"] and capability["evidence"]
        ):
            problems.append(f"Missing implementation evidence: {name}")
        if capability["status"] == "contract-blocked" and not (
            capability["blocker"] and capability["evidence"]
        ):
            problems.append(f"Unsubstantiated contract blocker: {name}")
        for example in capability["examples"]:
            if not (root / example).is_file():
                problems.append(f"Missing example: {name}: {example}")
        for evidence in capability["evidence"]:
            filename, _, test = evidence.partition("::")
            path = root / filename
            if not path.is_file() or (test and f"def {test}(" not in path.read_text()):
                problems.append(f"Missing regression evidence: {name}: {evidence}")
    if found != set(entries):
        problems.append("Catalog variants differ from inventory entrypoints")
    return problems


def acceptance_issues(catalog: Mapping[str, CapabilityRecord]) -> list[str]:
    """A green package check is insufficient to claim full semantic coverage."""
    return [
        name
        for name, row in sorted(catalog.items())
        if not (row["status"] == "implemented" and row["evidence"])
        and not (row["status"] == "contract-blocked" and row["blocker"] and row["evidence"])
    ]


if __name__ == "__main__":
    import sys
    from collections import Counter

    root = Path(__file__).resolve().parent
    catalog = cast(
        dict[str, SemanticCapability], json.loads((root / "semantic_capabilities.json").read_text())
    )
    entries = cast(dict[str, InventoryEntry], json.loads((root / "capabilities.json").read_text()))
    baseline = cast(
        dict[str, BaselineEntry],
        json.loads((root / "official_entrypoints_baseline.json").read_text()),
    )
    counts = Counter(row["status"] for row in catalog.values())
    print(", ".join(f"{count} {status}" for status, count in sorted(counts.items())))
    unfinished = acceptance_issues(catalog)
    if "--require-complete" in sys.argv:
        problems = audit_catalog(entries, catalog, baseline, root)
        discovered = {entry.name: entry.source for entry in official_entrypoints()}
        if discovered != {name: entry["source"] for name, entry in entries.items()}:
            problems.append("Discovered official entrypoints differ from inventory")
        if problems:
            print("\n".join(problems))
            raise SystemExit(1)
    if "--require-complete" in sys.argv and unfinished:
        print(
            f"Full acceptance is incomplete: {len(unfinished)} capability families need review or implementation."
        )
        raise SystemExit(1)
