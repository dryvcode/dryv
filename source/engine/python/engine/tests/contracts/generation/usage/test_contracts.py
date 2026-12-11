from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.usage import DryvUsage


def _usage() -> dict[str, object]:
    return {
        "version": "dryv/v1alpha1",
        "sources": {
            "authoring": {"ir": {"type": "ir", "path": "dryv.ir.yaml"}},
            "packs": {"local": {"path": "packs"}},
        },
        "destinations": {
            "backend": {"path": "src/generated", "choose": {"js.package_manager": "pnpm"}}
        },
        "authoring": {"source": {"$ref": "#/sources/authoring/ir"}},
        "packs": {
            "api": {
                "source": {"$ref": "#/sources/packs/local", "path": "backend/api"},
                "destination": {"$ref": "#/destinations/backend"},
                "inputs": {"package_name": "@example/api"},
            }
        },
    }


def test_usage_has_typed_sources_destinations_and_activation_refs() -> None:
    usage = DryvUsage.model_validate(_usage())
    assert usage.authoring_source.path == "dryv.ir.yaml"
    assert usage.packs["api"].source.path == "backend/api"
    assert usage.packs["api"].destination.root == []
    assert usage.destinations.code["backend"].choose["js.package_manager"] == "pnpm"


@pytest.mark.parametrize("tasks", [{}, {"workspace": "tasks", "sync": {"enabled": True}}])
def test_usage_rejects_platform_task_configuration(tasks: dict[str, object]) -> None:
    with pytest.raises(ValidationError) as error:
        DryvUsage.model_validate({**_usage(), "tasks": tasks})
    assert [(item["loc"], item["type"]) for item in error.value.errors()] == [
        (("tasks",), "extra_forbidden")
    ]


def test_activation_destination_ref_accepts_relative_root_segments() -> None:
    value = _usage()
    value["packs"]["api"]["destination"] = {  # type: ignore[index]
        "$ref": "#/destinations/backend",
        "root": ["src", "modules"],
    }
    usage = DryvUsage.model_validate(value)
    assert usage.packs["api"].destination.root == ["src", "modules"]


def test_code_destination_accepts_import_addressing() -> None:
    value = _usage()
    value["destinations"]["backend"]["imports"] = {  # type: ignore[index]
        "root": "src",
        "prefix": "@/",
    }
    usage = DryvUsage.model_validate(value)

    assert usage.destinations.code["backend"].imports is not None
    assert usage.destinations.code["backend"].imports.root == "src"
    assert usage.destinations.code["backend"].imports.prefix == "@/"


@pytest.mark.parametrize("root", ["../src", "/src", ".", r"src\\generated"])
def test_code_destination_rejects_invalid_import_roots(root: str) -> None:
    value = _usage()
    value["destinations"]["backend"]["imports"] = {  # type: ignore[index]
        "root": root,
        "prefix": "@/",
    }
    with pytest.raises(ValidationError, match="destination import root"):
        DryvUsage.model_validate(value)


@pytest.mark.parametrize("root", [["..", "modules"], ["src/modules"], [""], [r"src\\modules"]])
def test_activation_destination_ref_rejects_invalid_root_segments(root: list[str]) -> None:
    value = _usage()
    value["packs"]["api"]["destination"] = {  # type: ignore[index]
        "$ref": "#/destinations/backend",
        "root": root,
    }
    with pytest.raises(ValidationError, match="activation destination root"):
        DryvUsage.model_validate(value)


@pytest.mark.parametrize(
    "branch", ["#/destinations/ir/backend", "#/packs/backend", "#/sources/packs/local"]
)
def test_code_destination_rejects_wrong_ref_branch(branch: str) -> None:
    value = _usage()
    value["packs"]["api"]["destination"] = {"$ref": branch}  # type: ignore[index]
    with pytest.raises(ValidationError):
        DryvUsage.model_validate(value)


def test_authoring_source_uses_explicit_backend() -> None:
    value = _usage()
    value["sources"]["authoring"] = {  # type: ignore[index]
        "model": {
            "type": "typescript",
            "path": "dryv/contracts",
            "entrypoint": "index.ts",
        }
    }
    value["authoring"] = {"source": {"$ref": "#/sources/authoring/model"}}
    usage = DryvUsage.model_validate(value)
    assert usage.authoring_source.backend == "dryv.typescript"  # type: ignore[union-attr]
    assert usage.authoring_source.effective_entrypoint == "dryv/contracts/index.ts"  # type: ignore[union-attr]


def test_authoring_source_rejects_entrypoint_escape() -> None:
    value = _usage()
    value["sources"]["authoring"] = {  # type: ignore[index]
        "model": {
            "type": "python",
            "path": "dryv/contracts",
            "entrypoint": "../main.py",
        }
    }
    value["authoring"] = {"source": {"$ref": "#/sources/authoring/model"}}
    with pytest.raises(ValidationError, match="entrypoint"):
        DryvUsage.model_validate(value)


def test_old_flat_usage_is_rejected() -> None:
    with pytest.raises(ValidationError):
        DryvUsage.model_validate(
            {
                "version": "dryv/v1alpha1",
                "source": {"type": "ir", "path": "dryv.ir.yaml"},
                "destinations": {"backend": {"path": "src"}},
            }
        )


@pytest.mark.parametrize(
    ("field", "reference"),
    [
        ("source", "#/sources/packs/missing"),
        ("destination", "#/destinations/missing"),
    ],
)
def test_activation_rejects_unresolved_references(field: str, reference: str) -> None:
    value = _usage()
    if field == "source":
        value["packs"]["api"][field] = {"$ref": reference, "path": "backend/api"}  # type: ignore[index]
    else:
        value["packs"]["api"][field] = {"$ref": reference}  # type: ignore[index]
    with pytest.raises(ValidationError, match="undeclared"):
        DryvUsage.model_validate(value)


def test_activation_rejects_traversal_outside_collection() -> None:
    value = _usage()
    value["packs"]["api"]["source"]["path"] = "../outside"  # type: ignore[index]
    with pytest.raises(ValidationError, match="portable and relative"):
        DryvUsage.model_validate(value)


def test_destination_action_refs_resolve_by_stage() -> None:
    value = _usage()
    value["actions"] = {
        "imports": {"stage": "files", "commands": [{"run": ["biome", "$(files)"]}]},
        "typecheck": {"stage": "final", "commands": [{"run": ["tsc"]}]},
    }
    value["destinations"]["backend"]["actions"] = [  # type: ignore[index]
        {"$ref": "#/actions/imports"},
        {"$ref": "#/actions/typecheck"},
    ]
    usage = DryvUsage.model_validate(value)
    assert usage.resolved_actions("backend") == (("files", "imports"), ("final", "typecheck"))


@pytest.mark.parametrize(
    ("selection", "message"),
    [
        ([{"$ref": "#/actions/missing"}], "unknown action"),
        ([{"$ref": "#/packs/validate"}], "String should match pattern"),
        ([{"$ref": "#/actions/files/validate"}], "String should match pattern"),
        ([{"$ref": "#/actions/validate", "extra": 1}], "extra"),
        (
            [{"$ref": "#/actions/format"}, {"$ref": "#/actions/format"}],
            "duplicate action",
        ),
    ],
)
def test_destination_rejects_invalid_action_selections(
    selection: list[object], message: str
) -> None:
    value = _usage()
    value["actions"] = {
        "validate": {"stage": "files"},
        "format": {"stage": "files"},
    }
    value["destinations"]["backend"]["actions"] = selection  # type: ignore[index]
    with pytest.raises(ValidationError, match=message):
        DryvUsage.model_validate(value)


def _two_source_usage() -> dict[str, object]:
    value = _usage()
    value["sources"]["authoring"]["database"] = {  # type: ignore[index]
        "type": "ir",
        "path": "database.ir.yaml",
    }
    return value


def test_pack_activation_accepts_authoring_source_selector() -> None:
    value = _two_source_usage()
    value["packs"]["api"]["authoring"] = {"$ref": "#/sources/authoring/database"}  # type: ignore[index]
    usage = DryvUsage.model_validate(value)

    assert usage.packs["api"].authoring is not None
    assert usage.pack_authoring_source_name(usage.packs["api"]) == "database"
    assert usage.authoring_source_name == "ir"
    assert list(usage.referenced_authoring_sources()) == ["ir", "database"]


def test_pack_without_selector_keeps_project_activation() -> None:
    usage = DryvUsage.model_validate(_two_source_usage())

    assert usage.packs["api"].authoring is None
    assert usage.pack_authoring_source_name(usage.packs["api"]) == "ir"
    assert list(usage.referenced_authoring_sources()) == ["ir"]


def test_pack_authoring_selector_must_name_declared_source() -> None:
    value = _usage()
    value["packs"]["api"]["authoring"] = {"$ref": "#/sources/authoring/missing"}  # type: ignore[index]
    with pytest.raises(ValidationError, match="undeclared authoring source 'missing'"):
        DryvUsage.model_validate(value)


def test_ir_destination_binds_one_authoring_source() -> None:
    value = _two_source_usage()
    value["destinations"]["ir"] = {  # type: ignore[index]
        "database-ir": {
            "path": "state/ir",
            "authoring": {"$ref": "#/sources/authoring/database"},
        }
    }
    usage = DryvUsage.model_validate(value)
    bound = usage.destinations.ir["database-ir"].authoring
    assert bound is not None
    assert bound.name == "database"


def test_ir_destination_rejects_undeclared_authoring_source() -> None:
    value = _usage()
    value["destinations"]["ir"] = {  # type: ignore[index]
        "database-ir": {
            "path": "state/ir",
            "authoring": {"$ref": "#/sources/authoring/missing"},
        }
    }
    with pytest.raises(ValidationError, match="undeclared authoring source 'missing'"):
        DryvUsage.model_validate(value)


def test_ir_destinations_reject_duplicate_authoring_binding() -> None:
    value = _two_source_usage()
    value["destinations"]["ir"] = {  # type: ignore[index]
        "first": {
            "path": "state/ir",
            "authoring": {"$ref": "#/sources/authoring/database"},
        },
        "second": {
            "path": "state/other",
            "authoring": {"$ref": "#/sources/authoring/database"},
        },
    }
    with pytest.raises(ValidationError, match="bound to more than one IR destination"):
        DryvUsage.model_validate(value)


def test_client_settings_and_workspace_defaults_preserve_explicit_paths() -> None:
    usage = DryvUsage.model_validate(
        {
            **_usage(),
            "workspace": {"path": "tooling/codegen"},
            "servers": {
                "api": "http://localhost:8750",
                "templates": {
                    "jinja": {"url": "http://localhost:8765", "command": ["dryv-jinja", "serve"]}
                },
            },
            "ignore": ["private/", "!private/public.txt"],
            "migrations": {"pack": {"$ref": "#/sources/packs/local", "path": "postgres"}},
        }
    )
    assert usage.workspace.path == "tooling/codegen"
    assert usage.checkpoints.path == "tooling/codegen/.dryv/checkpoints"
    assert usage.migrations is not None
    assert usage.migrations.directory == "tooling/codegen/migrations"
    assert usage.authoring_source.path == "dryv.ir.yaml"
    assert usage.destinations.code["backend"].path == "src/generated"
    assert usage.servers.templates["jinja"].command == ["dryv-jinja", "serve"]
    explicit = DryvUsage.model_validate(
        {**_usage(), "workspace": {"path": "tools"}, "checkpoints": {"path": "history"}}
    )
    assert explicit.checkpoints.path == "history"


@pytest.mark.parametrize(
    "settings",
    [
        {"workspace": {"path": "../outside"}},
        {"workspace": {"path": "/absolute"}},
        {"workspace": {"path": "a//b"}},
        {"servers": {"api": "file:///tmp/socket"}},
        {"servers": {"api": "https://user:secret@example.test"}},
        {"servers": {"templates": {"bad name": {"url": "http://localhost"}}}},
        {"servers": {"templates": {"jinja": {"url": "http://localhost", "command": [""]}}}},
        {"ignore": [""]},
    ],
)
def test_invalid_client_settings_are_rejected(settings: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        DryvUsage.model_validate({**_usage(), **settings})


def test_reusable_commands_keep_wire_references_and_resolve_exact_argv() -> None:
    usage = DryvUsage.model_validate(
        {
            **_usage(),
            "commands": [
                {"id": "format-code", "run": ["bun", "x", "prettier", "$(files)"], "optional": True}
            ],
            "actions": {
                "first": {"stage": "files", "extensions": [".ts"], "commands": ["format-code"]},
                "second": {"stage": "files", "commands": ["format-code"]},
            },
        }
    )
    assert usage.actions.files["first"].commands == ["format-code"]
    assert usage.model_dump()["actions"]["files"]["first"]["commands"] == ["format-code"]
    first = usage.resolved_action_definition("files", "first")
    second = usage.resolved_action_definition("files", "second")
    assert first.commands == second.commands
    command = first.commands[0]
    assert not isinstance(command, str)
    assert command.run == ["bun", "x", "prettier", "$(files)"]
    assert command.optional is True
    assert command.id is None  # Registry identity does not replace executable candidate selection.


@pytest.mark.parametrize(
    ("commands", "actions", "message"),
    [
        ([{"id": "same", "run": ["bun"]}, {"id": "same", "run": ["uv"]}], {}, "unique IDs"),
        ([], {"unused": {"stage": "files", "commands": ["missing"]}}, "unknown command 'missing'"),
        (
            [{"id": "format", "run": ["bun", "$(files)"]}],
            {"check": {"stage": "final", "commands": ["format"]}},
            "cannot use $(files)",
        ),
        ([{"id": "not valid", "run": ["bun"]}], {}, "String should match pattern"),
        ([{"id": "empty", "run": []}], {}, "at least 1 item"),
    ],
)
def test_reusable_commands_reject_invalid_declarations_and_references(
    commands: list[object],
    actions: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        DryvUsage.model_validate({**_usage(), "commands": commands, "actions": actions})
