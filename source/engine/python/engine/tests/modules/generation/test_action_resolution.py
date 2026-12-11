import pytest

from dryv.engine.contracts.generation.actions import ActionOverrides, ActionSet, ChoiceGroup
from dryv.engine.modules.generation.action_resolution import (
    ActionContribution,
    ActionResolutionError,
    resolve_unit_actions,
)


def _contribution(
    pack: str, *, runtime: dict[str, str], dev: dict[str, str], files: tuple[str, ...] = ()
) -> ActionContribution:
    return ActionContribution(
        pack=pack,
        choose={"js.package_manager": ChoiceGroup(options=["pnpm", "npm", "bun", "yarn"])},
        dependencies={"runtime": runtime, "dev": dev},
        files=files,
        actions=ActionSet.model_validate(
            {
                "format": {
                    "stage": "files",
                    "extensions": [".ts"],
                    "commands": [
                        {"run": ["(pnpm|yarn)", "exec", "prettier", "--write", "$(files)"]},
                        {"run": ["npm", "exec", "--", "prettier", "--write", "$(files)"]},
                        {"run": ["bun", "x", "prettier", "--write", "$(files)"]},
                    ],
                },
                "install": {
                    "stage": "final",
                    "dependencies": {
                        "args": [
                            {
                                "dev": {
                                    "(pnpm|yarn)": ["-D"],
                                    "bun": ["--dev"],
                                    "npm": ["--save-dev"],
                                }
                            },
                            "$(name)@$(version)",
                        ]
                    },
                    "commands": [
                        {"run": ["(pnpm|bun|yarn)", "add"]},
                        {"run": ["npm", "install"]},
                    ],
                },
                "typecheck": {
                    "stage": "final",
                    "after": ["install"],
                    "commands": [{"run": ["pnpm", "exec", "tsc", "--noEmit"]}],
                },
            }
        ),
    )


def test_merged_install_has_runtime_and_dev_invocations() -> None:
    actions = resolve_unit_actions(
        (
            _contribution(
                "entities",
                runtime={"typeorm": "^0.3"},
                dev={},
                files=("src/entity.ts", "src/notes.md"),
            ),
            _contribution(
                "validation", runtime={}, dev={"typescript": "^5.8"}, files=("src/dto.ts",)
            ),
        )
    )
    assert [(action.stage, action.id) for action in actions] == [
        ("files", "format"),
        ("final", "install"),
        ("final", "typecheck"),
    ]
    assert actions[0].files == ("src/dto.ts", "src/entity.ts")
    assert actions[0].invocations[0].argv == (
        "pnpm",
        "exec",
        "prettier",
        "--write",
        "src/dto.ts",
        "src/entity.ts",
    )
    assert [invocation.argv for invocation in actions[1].invocations] == [
        ("pnpm", "add", "typeorm@^0.3"),
        ("pnpm", "add", "-D", "typescript@^5.8"),
    ]


def test_destination_choice_selects_exact_candidate() -> None:
    actions = resolve_unit_actions(
        (_contribution("entities", runtime={"typeorm": "^0.3"}, dev={}),),
        choices={"js.package_manager": "npm"},
    )
    assert actions[1].invocations[0].argv == ("npm", "install", "typeorm@^0.3")


def test_missing_after_target_is_an_error() -> None:
    contribution = _contribution("entities", runtime={}, dev={})
    actions = contribution.actions.model_copy(
        update={"final": {"typecheck": contribution.actions.final["typecheck"]}}
    )
    with pytest.raises(ActionResolutionError, match="missing action"):
        resolve_unit_actions(
            (
                ActionContribution(
                    pack="entities",
                    actions=actions,
                    choose=contribution.choose,
                    dependencies=contribution.dependencies,
                    files=(),
                ),
            )
        )


def test_destination_can_disable_action() -> None:
    actions = resolve_unit_actions(
        (_contribution("entities", runtime={}, dev={}),),
        overrides=ActionOverrides.model_validate({"final": {"typecheck": {"disable": True}}}),
    )
    assert "typecheck" not in [action.id for action in actions]


def test_destination_override_preserves_other_metadata_and_filters_files() -> None:
    actions = resolve_unit_actions(
        (_contribution("entities", runtime={}, dev={}, files=("src/a.ts", "src/b.json")),),
        overrides=ActionOverrides.model_validate(
            {
                "files": {
                    "format": {
                        "extensions": [".json"],
                        "commands": [{"run": ["formatter", "$(files)"], "optional": True}],
                    }
                }
            }
        ),
    )
    assert actions[0].files == ("src/b.json",)
    assert actions[0].invocations[0].argv == ("formatter", "src/b.json")
    assert actions[0].invocations[0].optional is True


def test_destination_after_override_detects_contradictory_order() -> None:
    contribution = _contribution("entities", runtime={}, dev={})
    with pytest.raises(ActionResolutionError, match="cycle"):
        resolve_unit_actions(
            (contribution,),
            overrides=ActionOverrides.model_validate(
                {"final": {"install": {"after": ["typecheck"]}}}
            ),
        )


def test_explicit_after_orders_destination_actions_even_if_mapping_is_reversed() -> None:
    actions = resolve_unit_actions(
        (_contribution("entities", runtime={}, dev={}, files=("src/entity.ts",)),),
        overrides=ActionOverrides.model_validate(
            {
                "files": {
                    "format": {
                        "after": ["imports"],
                        "commands": [{"run": ["prettier", "$(files)"]}],
                    },
                    "imports": {"commands": [{"run": ["biome", "$(files)"]}]},
                }
            }
        ),
    )
    assert [item.id for item in actions if item.stage == "files"] == ["imports", "format"]


def test_destination_can_define_exact_actions_for_all_unit_files() -> None:
    actions = resolve_unit_actions(
        (
            _contribution("entities", runtime={}, dev={}, files=("src/entity.ts",)),
            _contribution("validation", runtime={}, dev={}, files=("src/dto.ts",)),
        ),
        overrides=ActionOverrides.model_validate(
            {
                "files": {
                    "imports": {
                        "extensions": [".ts"],
                        "commands": [{"run": ["biome", "$(files)"]}],
                    }
                },
                "final": {
                    "test": {"commands": [{"run": ["bun", "test"]}]},
                },
            }
        ),
    )
    imports = next(item for item in actions if item.id == "imports")
    assert imports.origins == ("usage",)
    assert imports.invocations[0].argv == ("biome", "src/dto.ts", "src/entity.ts")
    assert next(item for item in actions if item.id == "test").invocations[0].argv == (
        "bun",
        "test",
    )


def test_project_action_supplies_command_and_selected_order_for_pack_requirement() -> None:
    pack = _contribution("entities", runtime={}, dev={}, files=("src/entity.ts",))
    project = ActionContribution(
        pack="usage",
        actions=ActionSet.model_validate(
            {
                "imports": {"stage": "files", "commands": [{"run": ["biome", "$(files)"]}]},
                "format": {"stage": "files", "commands": [{"run": ["prettier", "$(files)"]}]},
            }
        ),
        choose={},
        dependencies={"runtime": {}, "dev": {}},
        files=("src/entity.ts",),
    )
    actions = resolve_unit_actions((pack, project))
    assert [action.id for action in actions if action.stage == "files"] == [
        "imports",
        "format",
    ]
    assert next(action for action in actions if action.id == "format").invocations[0].argv == (
        "prettier",
        "src/entity.ts",
    )


def _install_contribution(
    pack: str,
    *,
    runtime: dict[str, str],
    dev: dict[str, str] | None = None,
    version_arg: object = None,
) -> ActionContribution:
    return ActionContribution(
        pack=pack,
        choose={"js.package_manager": ChoiceGroup(options=["bun", "npm"])},
        dependencies={"runtime": runtime, "dev": dev or {}},
        files=(),
        actions=ActionSet.model_validate(
            {
                "install": {
                    "stage": "final",
                    "dependencies": {
                        "args": [
                            {"dev": {"bun": ["--dev"], "npm": ["--save-dev"]}},
                            version_arg
                            if version_arg is not None
                            else {"pinned": "$(name)@$(version)", "any": "$(name)"},
                        ]
                    },
                    "commands": [
                        {"run": ["bun", "add"]},
                        {"run": ["npm", "install"]},
                    ],
                }
            }
        ),
    )


@pytest.mark.parametrize(
    ("previous", "incoming", "expected"),
    [
        ("*", "*", "*"),
        ("*", "^5", "^5"),
        ("^5", "*", "^5"),
        ("^5", "^5", "^5"),
    ],
)
def test_dependency_version_merge(previous: str, incoming: str, expected: str) -> None:
    actions = resolve_unit_actions(
        (
            _install_contribution("first", runtime={"tool": previous}),
            _install_contribution("second", runtime={"tool": incoming}),
        )
    )
    argument = "tool" if expected == "*" else f"tool@{expected}"
    assert actions[0].invocations[0].argv == ("bun", "add", argument)


def test_conflicting_specific_dependency_versions_fail() -> None:
    with pytest.raises(ActionResolutionError, match="conflicting versions"):
        resolve_unit_actions(
            (
                _install_contribution("first", runtime={"tool": "^4"}),
                _install_contribution("second", runtime={"tool": "^5"}),
            )
        )


def test_mixed_pinned_and_any_dependency_args_keep_scope_flags() -> None:
    contribution = _install_contribution(
        "pack",
        runtime={"typeorm": "^0.3", "reflect-metadata": "*"},
        dev={"prettier": "*", "typescript": "^5"},
    )
    actions = resolve_unit_actions((contribution,), choices={"js.package_manager": "npm"})
    assert [item.argv for item in actions[0].invocations] == [
        ("npm", "install", "reflect-metadata", "typeorm@^0.3"),
        ("npm", "install", "--save-dev", "prettier", "typescript@^5"),
    ]


def test_plain_version_pattern_rejects_any_dependency() -> None:
    contribution = _install_contribution(
        "pack", runtime={"prettier": "*"}, version_arg="$(name)@$(version)"
    )
    with pytest.raises(ActionResolutionError, match="only write a pinned form") as exc:
        resolve_unit_actions((contribution,))
    assert exc.value.code == "actions.dependencies.any_unsupported"


def test_reusable_install_commands_preserve_choices_dependencies_and_order() -> None:
    from dryv.engine.contracts.generation.usage import DryvUsage

    base = _contribution(
        "entities", runtime={"typeorm": "^0.3"}, dev={"typescript": "^5.8"}, files=("src/item.ts",)
    )
    install = base.actions.final["install"].model_dump()
    install["commands"] = ["install-other", "install-npm"]
    usage = DryvUsage.model_validate(
        {
            "version": "dryv/v1alpha1",
            "sources": {"authoring": {"main": {"type": "ir", "path": "main.yaml"}}, "packs": {}},
            "destinations": {},
            "authoring": {"source": {"$ref": "#/sources/authoring/main"}},
            "commands": [
                {"id": "install-other", "run": ["(pnpm|bun|yarn)", "add"]},
                {"id": "install-npm", "run": ["npm", "install"]},
            ],
            "actions": {"install": install},
        }
    )
    resolved = usage.resolved_action_definition("final", "install")
    contribution = ActionContribution(
        pack=base.pack,
        choose=base.choose,
        dependencies=base.dependencies,
        files=base.files,
        actions=ActionSet(
            files=base.actions.files, final={**base.actions.final, "install": resolved}
        ),
    )
    for runner in ["pnpm", "npm", "bun", "yarn"]:
        assert resolve_unit_actions(
            (contribution,), choices={"js.package_manager": runner}
        ) == resolve_unit_actions((base,), choices={"js.package_manager": runner})


def test_incompatible_install_definitions_name_the_packs_and_the_way_out() -> None:
    plain = ActionContribution(
        pack="client",
        choose={},
        dependencies={"runtime": {}, "dev": {}},
        files=(),
        actions=ActionSet.model_validate(
            {"install": {"stage": "final", "commands": [{"run": ["npm", "install"]}]}}
        ),
    )
    with_dependencies = _install_contribution("forms", runtime={"tool": "^4"})
    with pytest.raises(ActionResolutionError) as raised:
        resolve_unit_actions((plain, with_dependencies))
    message = str(raised.value)
    assert "final.install" in message and "client" in message and "forms" in message
    assert "dryv.yaml" in message and "actions" in message
