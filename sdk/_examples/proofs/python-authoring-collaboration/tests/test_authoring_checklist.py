"""Check public authoring examples independently of compiler or Engine acceptance."""

import ast
import json
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from typing import Literal, TypedDict, cast

import pytest
from dryv.author import dryv

ROOT = Path(__file__).resolve().parents[1]


class Capability(TypedDict):
    id: str
    section: int
    declaration: str
    public_api: str
    example: str
    authoring: Literal["passing", "failing", "not checked"]
    compilation: Literal["passing", "failing", "not checked"]
    diagnostic: str | None
    baseline_entrypoints: list[str]


class Section(TypedDict):
    order: int
    name: str
    review: str


class Checklist(TypedDict):
    scope: str
    baseline: str
    sections: list[Section]
    capabilities: list[Capability]


def checklist() -> Checklist:
    return cast(Checklist, json.loads((ROOT / "authoring_checklist.json").read_text()))


@lru_cache
def author_names(example: str) -> frozenset[str]:
    path = ROOT / example
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert ".modules" not in node.module, f"Internal import in {example}"
            assert ".contracts" not in node.module, f"Serialized contract import in {example}"
            assert not node.module.startswith(("dryv.compiler", "dryv.engine"))
    module = import_module(example.removesuffix(".py").replace("/", "."))
    app = module.app
    assert isinstance(app, dryv.App)
    first = frozenset(item.name for item in app.snapshot().declarations)
    assert first == frozenset(item.name for item in app.snapshot().declarations)
    return first


@pytest.mark.parametrize("capability", checklist()["capabilities"], ids=lambda row: row["id"])
def test_public_declaration_can_be_authored(capability: Capability) -> None:
    assert capability["declaration"] in author_names(capability["example"])


def test_checklist_sections_have_explicit_order_and_distinct_entries() -> None:
    data = checklist()
    assert [section["order"] for section in data["sections"]] == list(range(1, 13))
    assert len({row["id"] for row in data["capabilities"]}) == len(data["capabilities"])
    for row in data["capabilities"]:
        assert row["public_api"]
        assert 1 <= row["section"] <= 12
        if row["authoring"] == "failing" or row["compilation"] == "failing":
            assert row["diagnostic"], row["id"]


def test_property_factory_baseline_is_mapped_without_counting_aliases_as_missing() -> None:
    baseline = cast(
        dict[str, object], json.loads((ROOT / "official_entrypoints_baseline.json").read_text())
    )
    expected = {
        name
        for name in baseline
        if name.startswith(("python:prop", "typescript:property.")) or name == "typescript:property"
    }
    mapped = {name for row in checklist()["capabilities"] for name in row["baseline_entrypoints"]}
    assert mapped == expected


def test_every_supported_string_format_has_a_public_example() -> None:
    from typing import get_args

    from dryv.author.contracts import StringFormat, StringPropertyState

    from capability_examples.propertymatrix import app

    formats = {
        item.state.format
        for item in app.snapshot().declarations
        if isinstance(item.state, StringPropertyState) and item.state.format is not None
    }
    assert formats == set(get_args(StringFormat))
