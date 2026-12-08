"""Discover maintained public SDK entrypoints without changing source files."""

from __future__ import annotations

import inspect
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import TypedDict, cast

import dryv_author

REPO = Path(__file__).resolve().parents[4]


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


def python_entrypoints() -> list[Entrypoint]:
    result: list[Entrypoint] = []
    names = public_names(dryv_author)
    for name in sorted(names):
        target: object = getattr(dryv_author, name)
        module = inspect.getmodule(target)
        source: str = getattr(module, "__file__", "metadata") or "metadata"
        if "/dryv_author/" not in source and source != "metadata":
            source = "runtime:" + ("metadata" if module is None else module.__name__)
        result.append(Entrypoint(f"python:{name}", source.split("/dryv_author/")[-1]))
        for member, value in inspect.getmembers(target):
            if member.startswith("_") or not callable(value):
                continue
            if inspect.ismethod(value) or inspect.isfunction(value):
                result.append(
                    Entrypoint(f"python:{name}.{member}", source.split("/dryv_author/")[-1])
                )
    return result


def namespace_entrypoints() -> list[Entrypoint]:
    """Namespace objects are not functions; inspecting only callable exports misses their APIs."""
    result: list[Entrypoint] = []

    def visit(prefix: str, value: object, seen: frozenset[type[object]]) -> None:
        kind = type(value)
        if kind in seen:
            return
        module = inspect.getmodule(kind)
        if module is None or not module.__name__.startswith("dryv_author"):
            return
        source = (getattr(module, "__file__", "metadata") or "metadata").split("/dryv_author/")[-1]
        if kind.__name__ == "_StringApi":
            # String format helpers are public dynamic attributes backed by the SDK's format table.
            formats: object = vars(module).get("_STRING_FORMATS")
            if not isinstance(formats, dict):
                raise TypeError("String API format table is missing")
            for format_name in cast(dict[object, object], formats):
                if not isinstance(format_name, str) or not callable(getattr(value, format_name)):
                    raise TypeError("String API format names must identify callable helpers")
                result.append(Entrypoint(f"python:{prefix}.{format_name}", source))
        for name, member in inspect.getmembers(value):
            if name.startswith("_"):
                continue
            if inspect.ismethod(member) or inspect.isfunction(member):
                result.append(Entrypoint(f"python:{prefix}.{name}", source))
            elif type(member).__name__.endswith("Api"):
                visit(f"{prefix}.{name}", member, seen | {kind})

    for name in public_names(dryv_author):
        target: object = getattr(dryv_author, name)
        if type(target).__name__.endswith("Api"):
            visit(name, target, frozenset())
    return result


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
                *namespace_entrypoints(),
                *typescript_entrypoints(),
            )
        }.values()
    )


def capability_name(entrypoint: str, domain: str) -> str:
    """Group declaration-family aliases; member variants remain individually tracked."""
    name = entrypoint.split(":", 1)[1].split(".", 1)[0]
    aliases = {
        "AppDeclaration": "Application",
        "ApplicationDeclaration": "Application",
        "application": "Application",
        "QueryDeclaration": "Read",
        "ReadQuery": "Read",
        "ReadQueryState": "Read",
        "readQuery": "Read",
        "read_query": "Read",
        "FieldSpec": "Field",
        "SchemaFieldSpec": "Field",
        "SchemaFieldState": "Field",
        "field": "Field",
        "workflow": "Workflow",
        "theme": "Theme",
        "view": "View",
        "surface": "Surface",
        "operation": "Operation",
        "projection": "Projection",
        "schema": "Schema",
        "policy": "Policy",
        "failure": "Failure",
        "event": "Event",
        "storage": "Storage",
        "StorageFacet": "Storage",
        "transaction_query": "Transaction",
        "transactionQuery": "Transaction",
    }
    name = aliases.get(name, re.sub(r"(?:Declaration|State)$", "", name))
    normalized = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", name).replace("_", "-").lower()
    return f"{domain}.{normalized}"


class CapabilityRecord(TypedDict):
    status: str
    evidence: list[str]
    blocker: str | None


def acceptance_issues(catalog: dict[str, CapabilityRecord]) -> list[str]:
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

    catalog = cast(
        dict[str, CapabilityRecord],
        json.loads(Path(__file__).with_name("semantic_capabilities.json").read_text()),
    )
    counts = Counter(row["status"] for row in catalog.values())
    print(", ".join(f"{count} {status}" for status, count in sorted(counts.items())))
    unfinished = acceptance_issues(catalog)
    if "--require-complete" in sys.argv and unfinished:
        print(
            f"Full acceptance is incomplete: {len(unfinished)} capability families need review or implementation."
        )
        raise SystemExit(1)
