"""New official entrypoints must never disappear silently from the design inventory."""

import json
from pathlib import Path
from typing import TypedDict, cast

from capability_inventory import audit_catalog, official_entrypoints


class InventoryEntry(TypedDict):
    source: str
    capability: str
    domain: str
    status: str
    prototype: str
    evidence: list[str]


class BaselineEntry(TypedDict):
    source: str
    capability: str


def test_rewrite_preserves_original_capability_obligations() -> None:
    root = Path(__file__).resolve().parents[2]
    original = cast(
        dict[str, BaselineEntry],
        json.loads((root / "official_entrypoints_baseline.json").read_text()),
    )
    current = cast(dict[str, InventoryEntry], json.loads((root / "capabilities.json").read_text()))
    assert original.keys() <= current.keys()
    # Original names remain obligations. Their coarse discovery bucket is historical,
    # while reviewed capabilities may regroup aliases and separate semantic behaviors.
    assert all(current[name]["capability"] for name in original)


def test_official_exports_and_declared_methods_have_inventory_rows() -> None:
    path = Path(__file__).resolve().parents[2] / "capabilities.json"
    documented = cast(dict[str, InventoryEntry], json.loads(path.read_text()))
    discovered = {entry.name: entry.source for entry in official_entrypoints()}
    assert discovered == {name: row["source"] for name, row in documented.items()}
    allowed = {
        "properties",
        "schemas",
        "projections",
        "storage",
        "expressions",
        "reads",
        "transactions",
        "interfaces",
        "composition",
        "interaction",
        "workflows",
        "mutations",
        "behavior",
        "foundation",
    }
    assert all(row["domain"] in allowed for row in documented.values())
    assert all(not Path(row["source"]).is_absolute() for row in documented.values())

    assert all(
        row["status"] in {"implemented", "partial", "missing", "contract-blocked"}
        for row in documented.values()
    )
    root = path.parent
    for row in documented.values():
        assert row["prototype"]
        if row["status"] == "implemented":
            assert row["evidence"]
            assert all((root / evidence.split("::")[0]).is_file() for evidence in row["evidence"])


def test_inventory_includes_generic_projection_methods_and_runtime_exports() -> None:
    import subprocess

    from tests.support.compilation import REPO

    path = Path(__file__).resolve().parents[2] / "capabilities.json"
    documented = cast(dict[str, InventoryEntry], json.loads(path.read_text()))
    required = {
        "typescript:ProjectionDeclaration.pick",
        "typescript:ProjectionDeclaration.omit",
        "typescript:ProjectionDeclaration.rename",
        "typescript:ProjectionDeclaration.usage",
    }
    assert required <= documented.keys()
    module = REPO / "source/plugins/authoring/typescript/author/dist/index.js"
    program = f"console.log(JSON.stringify(Object.keys(await import({json.dumps(str(module))}))));"
    result = subprocess.run(["bun", "-e", program], check=True, capture_output=True, text=True)
    exported = cast(list[str], json.loads(result.stdout))
    assert {f"typescript:{name}" for name in exported} <= documented.keys()


def test_python_public_names_include_augmented_export_lists() -> None:
    from types import ModuleType

    from capability_inventory import public_names

    module = ModuleType("consumer")
    exported = ["First"]
    vars(module)["__all__"] = exported
    exported.extend(["Second"])
    assert public_names(module) == ["First", "Second"]


class Capability(TypedDict):
    owner: str
    canonical: str
    status: str
    prototype: list[str]
    defaults: str
    typing: str
    checks: str
    examples: list[str]
    evidence: list[str]
    variants: list[str]
    covered_variants: list[str]
    blocker: str | None


def test_semantic_catalog_covers_every_surface_and_cannot_hide_partial_variants() -> None:
    root = Path(__file__).resolve().parents[2]
    entries = cast(dict[str, InventoryEntry], json.loads((root / "capabilities.json").read_text()))
    catalog = cast(
        dict[str, Capability], json.loads((root / "semantic_capabilities.json").read_text())
    )
    found: set[str] = set()
    for key, capability in catalog.items():
        assert capability["owner"] and capability["canonical"] and capability["defaults"]
        assert capability["typing"] and capability["checks"]
        assert capability["variants"]
        assert not found.intersection(capability["variants"])
        found.update(capability["variants"])
        covered = set(capability["covered_variants"])
        assert covered == {
            name for name in capability["variants"] if entries[name]["status"] == "implemented"
        }
        for name in capability["variants"]:
            assert entries[name]["capability"] == key
        assert (capability["status"] == "implemented") == (covered == set(capability["variants"]))
        if capability["status"] == "implemented":
            assert capability["prototype"] and capability["examples"] and capability["evidence"]
        if capability["status"] == "contract-blocked":
            assert capability["blocker"] and capability["evidence"]
        for evidence in capability["evidence"]:
            filename, _, test = evidence.partition("::")
            text = (root / filename).read_text()
            assert not test or f"def {test}(" in text, evidence
    assert found == set(entries)
    baseline = cast(
        dict[str, BaselineEntry],
        json.loads((root / "official_entrypoints_baseline.json").read_text()),
    )
    assert audit_catalog(entries, catalog, baseline, root) == []


def test_namespace_discovery_does_not_skip_nested_property_factories() -> None:
    discovered = {item.name for item in official_entrypoints()}
    assert {
        "python:prop.string.uuid",
        "python:prop.number.uint16",
        "python:prop.temporal.instant",
        "python:prop.generic.define",
    } <= discovered


def test_acceptance_gate_does_not_confuse_inventory_presence_with_completion() -> None:
    from capability_inventory import acceptance_issues

    assert acceptance_issues(
        {"unfinished": {"status": "partial", "blocker": None, "evidence": ["passing_test"]}}
    ) == ["unfinished"]
    assert acceptance_issues(
        {"fake-blocker": {"status": "contract-blocked", "blocker": None, "evidence": []}}
    ) == ["fake-blocker"]
    assert (
        acceptance_issues(
            {"done": {"status": "implemented", "blocker": None, "evidence": ["passing_test"]}}
        )
        == []
    )
