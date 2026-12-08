from __future__ import annotations

import json
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from dryv.engine.contracts.generation.usage import DryvUsage, TaskRegistry
from tests.contracts.generation.usage.test_contracts import _usage
from tests.support.paths import SCHEMAS_ROOT

HASH = "a" * 64


def _schema(name: str) -> dict[str, Any]:
    schema: dict[str, Any] = json.loads((SCHEMAS_ROOT / name).read_text(encoding="utf-8"))
    return schema


def _entry(**changes: object) -> dict[str, object]:
    base: dict[str, object] = {
        "path": "tasks/todo/001-x.md",
        "id": "TSK-ABC",
        "title": "X",
        "type": "task",
        "tags": ["a"],
        "sha256": HASH,
        "size": 10,
        "updatedAt": "2026-11-29T01:44:44Z",
    }
    return {**base, **changes}


def test_usage_without_tasks_block_is_unchanged() -> None:
    assert DryvUsage.model_validate(_usage()).tasks is None


def test_usage_accepts_full_tasks_block() -> None:
    block = {
        "workspace": "tasks",
        "idPrefix": "TSK",
        "documents": ["docs", "notes"],
        "identity": {"name": "Ada"},
        "quality": {"mode": "warn", "minTaskWords": 20},
        "organization": {"weekStart": 1},
        "sync": {"enabled": True, "ignore": ["*.draft.md"]},
        "git": {"track": True},
    }
    usage = DryvUsage.model_validate({**_usage(), "tasks": block})
    assert usage.tasks is not None
    assert usage.tasks.git.track is True
    assert usage.tasks.sync.enabled is True
    assert DryvUsage.model_validate({**_usage(), "tasks": {}}).tasks.git.track is False  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "block",
    [
        {"workspace": "../x"},
        {"workspace": "/abs"},
        {"workspace": "."},
        {"documents": ["a/../b"]},
        {"git": {"track": "yes"}},
        {"git": {"other": True}},
        {"sync": {"enabled": "yes"}},
        {"quality": {"mode": "strict"}},
        {"identity": {"name": ""}},
        {"unknown": 1},
    ],
)
def test_usage_rejects_bad_tasks_blocks(block: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        DryvUsage.model_validate({**_usage(), "tasks": block})


def test_usage_schema_declares_the_same_tasks_fields_as_the_contract() -> None:
    schema = _schema("dryv.schema.json")
    declared = schema["$defs"]["tasksSettings"]["properties"]
    from dryv.engine.contracts.generation.usage import TasksSettings

    assert set(declared) == set(TasksSettings.model_fields)
    assert schema["properties"]["tasks"] == {"$ref": "#/$defs/tasksSettings"}


def test_registry_round_trips_the_platform_shape() -> None:
    text = yaml.safe_dump(
        {
            "version": 1,
            "sync": {"workspaceId": None, "revision": None},
            "entries": [_entry(), _entry(path="docs/a.png", id=None, type="attachment", tags=[])],
        }
    )
    registry = TaskRegistry.model_validate(yaml.safe_load(text))
    assert [entry.path for entry in registry.entries] == ["tasks/todo/001-x.md", "docs/a.png"]


@pytest.mark.parametrize(
    "change",
    [
        {"sha256": "xyz"},
        {"path": "../x.md"},
        {"size": 2_000_000},
        {"tags": ["a", "a"]},
        {"updatedAt": "yesterday"},
    ],
)
def test_registry_rejects_bad_entries(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TaskRegistry.model_validate({"version": 1, "entries": [_entry(**change)]})


def test_registry_requires_known_version_and_no_extra_keys() -> None:
    with pytest.raises(ValidationError):
        TaskRegistry.model_validate({"version": 2, "entries": []})
    with pytest.raises(ValidationError):
        TaskRegistry.model_validate({"version": 1, "entries": [], "extra": 1})


def test_registry_schema_matches_the_contract() -> None:
    schema = _schema("dryv.task.schema.json")
    entry = schema["$defs"]["entry"]
    assert set(entry["properties"]) == {
        "path",
        "id",
        "title",
        "type",
        "tags",
        "sha256",
        "size",
        "updatedAt",
    }
    assert set(entry["required"]) == set(entry["properties"])
    assert schema["properties"]["version"] == {"const": 1}
