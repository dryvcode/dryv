from __future__ import annotations

import pytest
from pydantic import ValidationError

from dryv.engine.contracts.generation.packs import (
    DryvPack,
    ExportTemplateDefinition,
    GlobalTemplateDefinition,
    NeedReference,
    PackInputDeclaration,
    SelectionTemplateDefinition,
)


def _pack(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        "version": "dryv.pack/v1alpha1",
        "key": "example.typescript",
        "source": "templates",
        "info": {"title": "Example", "version": "1.0.0"},
        "plugins": [{"name": "jinja", "extensions": [".j2"]}],
        "selections": {
            "entities": {
                "subject": "schema",
                "filter": {"all": {"facet": "storage", "tags": ["public"]}},
                "scope": "each",
            }
        },
        "templates": {
            "entity": {
                "$ref": "#/selections/entities",
                "output": {
                    "name": "$(subject.name.kebab)",
                    "symbol": "$(subject.name.pascal)Entity",
                },
            }
        },
    }
    value.update(overrides)
    return value


def test_pack_parses_locked_task_01_shape() -> None:
    pack = DryvPack.model_validate(_pack())

    assert pack.source == "templates"
    assert pack.selections["entities"].subject == "schema"
    template = pack.templates["entity"]
    assert isinstance(template, SelectionTemplateDefinition)
    assert template.selection.key == "entities"
    assert template.output is not None
    assert template.output.symbol == "$(subject.name.pascal)Entity"


def test_pack_supports_global_template() -> None:
    pack = DryvPack.model_validate(_pack(templates={"package": {}}))

    assert isinstance(pack.templates["package"], GlobalTemplateDefinition)


def test_pack_supports_export_template_and_default_barrel() -> None:
    pack = DryvPack.model_validate(
        _pack(
            templates={
                "entity": {"$ref": "#/selections/entities"},
                "index": {"exports": [{"$ref": "#/templates/entity"}]},
            }
        )
    )

    template = pack.templates["index"]
    assert isinstance(template, ExportTemplateDefinition)
    assert template.barrel == "all"
    assert template.exports[0].ref.key == "entity"


def test_pack_supports_barrel_each_and_barrel_to_barrel_refs() -> None:
    pack = DryvPack.model_validate(
        _pack(
            templates={
                "entity": {"$ref": "#/selections/entities"},
                "models": {
                    "barrel": "each",
                    "exports": [{"$ref": "#/templates/entity"}],
                },
                "root": {"exports": [{"$ref": "#/templates/models"}]},
            }
        )
    )

    models = pack.templates["models"]
    root = pack.templates["root"]
    assert isinstance(models, ExportTemplateDefinition)
    assert models.barrel == "each"
    assert isinstance(root, ExportTemplateDefinition)
    assert root.exports[0].ref.key == "models"


def test_template_rejects_top_level_selection_ref_with_exports() -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(
            _pack(
                templates={
                    "invalid": {
                        "$ref": "#/selections/entities",
                        "exports": [{"$ref": "#/templates/invalid"}],
                    }
                }
            )
        )


def test_pack_rejects_missing_selection_reference() -> None:
    with pytest.raises(ValidationError, match="missing selection"):
        DryvPack.model_validate(_pack(templates={"entity": {"$ref": "#/selections/missing"}}))


def test_pack_rejects_missing_template_reference() -> None:
    with pytest.raises(ValidationError, match="missing template"):
        DryvPack.model_validate(
            _pack(
                templates={
                    "entity": {
                        "$ref": "#/selections/entities",
                        "imports": [{"$ref": "#/templates/missing"}],
                    }
                }
            )
        )


def test_pack_rejects_wrong_ref_prefixes() -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(templates={"entity": {"$ref": "#/templates/entity"}}))

    with pytest.raises(ValidationError):
        DryvPack.model_validate(
            _pack(
                templates={
                    "entity": {
                        "$ref": "#/selections/entities",
                        "imports": [{"$ref": "#/selections/entities"}],
                    }
                }
            )
        )


def test_output_supports_name_path_symbol_and_named_symbols() -> None:
    pack = DryvPack.model_validate(
        _pack(
            templates={
                "entity": {
                    "$ref": "#/selections/entities",
                    "output": {
                        "name": "$(subject.name.kebab)",
                        "path": ["$(feature.name.kebab)", "$(group.name.snake)-generated"],
                        "symbol": "$(subject.name.pascal)Entity",
                    },
                }
            }
        )
    )
    template = pack.templates["entity"]
    assert isinstance(template, SelectionTemplateDefinition)
    assert template.output is not None
    assert template.output.path == [
        "$(feature.name.kebab)",
        "$(group.name.snake)-generated",
    ]

    multi = DryvPack.model_validate(
        _pack(
            templates={
                "entity": {
                    "$ref": "#/selections/entities",
                    "output": {
                        "symbols": {
                            "model": "$(subject.name.pascal)",
                            "identifier": "$(subject.name.pascal)Id",
                        }
                    },
                }
            }
        )
    )
    multi_template = multi.templates["entity"]
    assert isinstance(multi_template, SelectionTemplateDefinition)
    assert multi_template.output is not None
    assert multi_template.output.symbols == {
        "model": "$(subject.name.pascal)",
        "identifier": "$(subject.name.pascal)Id",
    }


@pytest.mark.parametrize("key", ["packageName", "package-name", "PackageName"])
def test_pack_rejects_non_context_input_keys(key: str) -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(inputs={key: {"type": "string"}}))


@pytest.mark.parametrize("key", ["modelName", "model-name", "ModelName"])
def test_output_rejects_non_context_symbol_keys(key: str) -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(
            _pack(
                templates={
                    "entity": {
                        "$ref": "#/selections/entities",
                        "output": {"symbols": {key: "Entity"}},
                    }
                }
            )
        )


def test_output_accepts_primary_symbol_with_named_symbols() -> None:
    pack = DryvPack.model_validate(
        _pack(
            templates={
                "entity": {
                    "$ref": "#/selections/entities",
                    "output": {
                        "symbol": "Entity",
                        "symbols": {"model": "Entity"},
                    },
                }
            }
        )
    )
    output = pack.templates["entity"].output
    assert output is not None
    assert output.symbol == "Entity"
    assert output.symbols == {"model": "Entity"}


def test_output_rejects_unknown_or_malformed_interpolation() -> None:
    for value in (
        "$(subject.name.unknown)",
        "$(banana.name.kebab)",
        "$(subject.name.kebab",
        "$(subject.name.kebab))",
        "$subject.name.kebab",
    ):
        with pytest.raises(ValidationError):
            DryvPack.model_validate(
                _pack(
                    templates={
                        "entity": {
                            "$ref": "#/selections/entities",
                            "output": {"name": value},
                        }
                    }
                )
            )


def test_output_path_rejects_embedded_directory_separator() -> None:
    with pytest.raises(ValidationError, match="one portable segment"):
        DryvPack.model_validate(
            _pack(
                templates={
                    "entity": {
                        "$ref": "#/selections/entities",
                        "output": {"path": ["$(feature.name.kebab)/models"]},
                    }
                }
            )
        )


def test_requirements_are_flat_and_extension_claims_are_unique() -> None:
    pack = DryvPack.model_validate(
        _pack(
            plugins=[
                {"name": "jinja", "version": "^1.0", "extensions": [".j2"]},
                {"name": "handlebars", "extensions": [".hbs"]},
            ]
        )
    )
    assert [plugin.name for plugin in pack.plugins] == ["jinja", "handlebars"]

    with pytest.raises(ValidationError, match="claimed by both"):
        DryvPack.model_validate(
            _pack(
                plugins=[
                    {"name": "jinja", "extensions": [".j2"]},
                    {"name": "other", "extensions": [".j2"]},
                ]
            )
        )


def test_pack_input_default_must_match_declared_type() -> None:
    PackInputDeclaration(type="number[]", default=[1, 2.5])
    PackInputDeclaration(type="boolean[]", default=[])

    with pytest.raises(ValidationError, match="declared type"):
        PackInputDeclaration(type="boolean", default="true")


def test_pack_source_accepts_dot_and_portable_relative_directory() -> None:
    assert DryvPack.model_validate(_pack(source=".")).source == "."
    assert DryvPack.model_validate(_pack(source="src/templates")).source == "src/templates"


@pytest.mark.parametrize(
    "source",
    [
        "/templates",
        "../templates",
        "./templates",
        "templates/../src",
        "templates//src",
        r"templates\src",
    ],
)
def test_pack_source_rejects_unsafe_or_noncanonical_paths(source: str) -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(source=source))


def test_registry_keys_are_typed_and_validated() -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(
            _pack(selections={"bad.key": {"subject": "schema", "scope": "each"}})
        )


def test_removed_pack_contexts_and_artifacts_are_not_compatibility_aliases() -> None:
    for removed_key in ("contexts", "artifacts"):
        with pytest.raises(ValidationError):
            DryvPack.model_validate(_pack(**{removed_key: {}}))


@pytest.mark.parametrize(
    ("slot", "strength", "required"),
    [
        ("schema.validation", "required", True),
        ("schema.persistence", "recommended", False),
        ("property.enum.types", "optional", False),
        ("operation.server", "required", True),
        ("module.provider", "optional", False),
    ],
)
def test_needs_are_keyed_by_stable_semantic_slot(slot: str, strength: str, required: bool) -> None:
    pack = DryvPack.model_validate(_pack(needs={slot: strength}))
    assert slot in pack.needs
    assert pack.needs[slot].strength == strength
    assert pack.needs[slot].required is required


def test_need_refs_resolve_to_real_semantic_keys() -> None:
    pack = DryvPack.model_validate(
        _pack(
            needs={"schema.validation": "required"},
            templates={
                "entity": {
                    "$ref": "#/selections/entities",
                    "imports": [{"$ref": "#/needs/schema.validation"}],
                }
            },
        )
    )
    template = pack.templates["entity"]
    assert isinstance(template, SelectionTemplateDefinition)
    assert template.imports is not None
    need = template.imports[0]
    assert isinstance(need, NeedReference)
    assert need.ref.slot == "schema.validation"


def test_operation_server_slot_uses_operation_subjects() -> None:
    pack = DryvPack.model_validate(
        _pack(
            selections={"operations": {"subject": "operation", "scope": "each"}},
            templates={
                "handler": {
                    "$ref": "#/selections/operations",
                    "output": {"symbol": "$(subject.name.pascal)Handler"},
                }
            },
            provides={"operation.server": {"$ref": "#/templates/handler"}},
        )
    )

    assert "operation.server" in pack.provides


@pytest.mark.parametrize(
    "needs",
    [
        ["schema.validation"],
        {"required": ["schema.validation"]},
        {"schema.validation": "always"},
    ],
)
def test_removed_or_invalid_needs_shapes_are_rejected(needs: object) -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(needs=needs))


def test_removed_per_template_renderer_and_resource_are_rejected() -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(
            _pack(
                templates={
                    "entity": {
                        "$ref": "#/selections/entities",
                        "renderer": {"$ref": "#/requires/renderers/jinja"},
                        "resource": "templates/entity.j2",
                    }
                }
            )
        )


def test_removed_nested_requires_shape_is_rejected() -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(
            _pack(
                requires={
                    "renderers": {"jinja": {"name": "jinja"}},
                    "destinations": {"source": {}},
                }
            )
        )


def test_info_owns_discovery_metadata() -> None:
    pack = DryvPack.model_validate(
        _pack(
            info={
                "title": "Pack",
                "version": "1",
                "purpose": "persistence",
                "summary": "TypeORM entities.",
                "languages": ["typescript"],
                "frameworks": ["typeorm"],
                "tags": ["entities", "orm"],
            }
        )
    )
    assert pack.info.purpose == "persistence"
    assert pack.info.frameworks == ["typeorm"]


def test_legacy_pack_has_unknown_support_and_preserves_serialized_info() -> None:
    info = DryvPack.model_validate(_pack()).info
    assert info.lifecycle is None
    assert info.supports_engine("0.1.0") is None
    assert info.model_dump(mode="json") == {
        "title": "Example",
        "version": "1.0.0",
        "description": None,
        "purpose": None,
        "summary": None,
        "languages": [],
        "frameworks": [],
        "tags": [],
    }


@pytest.mark.parametrize("lifecycle", ["stable", "preview", "experimental", "deprecated"])
def test_lifecycle_does_not_imply_support(lifecycle: str) -> None:
    info = {"title": "Pack", "version": "2", "lifecycle": lifecycle}
    assert DryvPack.model_validate(_pack(info=info)).info.supports_engine("1.0.0") is None
    info["engine"] = ">=0.1.0 <0.2.0"
    parsed = DryvPack.model_validate(_pack(info=info)).info
    assert parsed.lifecycle == lifecycle
    assert parsed.supports_engine("0.1.0") is True
    assert parsed.supports_engine("0.2.0") is False
    assert parsed.supports_engine("0.1.1-rc.1") is None


def test_deprecated_pack_can_name_a_replacement() -> None:
    info = {
        "title": "Example",
        "version": "1",
        "lifecycle": "deprecated",
        "replacement": "example.models",
        "deprecation": "Use the models pack for new projects.",
        "engine": "0.1.0",
    }
    parsed = DryvPack.model_validate(_pack(info=info)).info
    assert parsed.model_dump(exclude_defaults=True) == info
    assert parsed.supports_engine("0.1.0") is True


@pytest.mark.parametrize(
    ("constraint", "supported", "unsupported"),
    [
        ("=1.2.3", "1.2.3", "1.2.4"),
        ("==1.2.3", "1.2.3", "1.2.2"),
        (">1.2.9, <=1.2.10", "1.2.10", "1.2.9"),
        (">=0.1.0 ,<1.0.0", "0.99.99", "1.0.0"),
        (">=1.2.3 <=1.2.3", "1.2.3", "1.2.2"),
    ],
)
def test_engine_support_without_lifecycle(
    constraint: str, supported: str, unsupported: str
) -> None:
    info = DryvPack.model_validate(
        _pack(info={"title": "Pack", "version": "1", "engine": constraint})
    ).info
    assert info.lifecycle is None
    assert info.supports_engine(supported) is True
    assert info.supports_engine(unsupported) is False


@pytest.mark.parametrize(
    "constraint",
    [
        "",
        "*",
        "^1.0.0",
        ">=1",
        "1.0.0-beta",
        "01.0.0",
        "1000000000.0.0",
        "1.0.0,,1.0.0",
        "<0.0.0",
        ">1.2.3 <1.2.4",
        "1.2.3 1.2.4",
        ">=1.2.3 <1.2.3",
    ],
)
def test_invalid_or_impossible_engine_support(constraint: str) -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(info={"title": "Pack", "version": "1", "engine": constraint}))


@pytest.mark.parametrize(
    "info",
    [
        {"lifecycle": "unknown"},
        {"lifecycle": "archived"},
        {"lifecycle": None},
        {"lifecycle": "preview", "deprecation": "Moving on."},
        {"replacement": "example.models"},
        {"lifecycle": "deprecated", "deprecation": "  "},
        {"lifecycle": "deprecated", "replacement": "foo/bar"},
        {"lifecycle": "deprecated", "replacement": "example.typescript"},
        {"purpose": "Persistence"},
        {"purpose": "persistence", "tags": ["has space"]},
        {"purpose": "persistence", "unknown": True},
    ],
)
def test_info_rejects_malformed_discovery_values(info: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(info={"title": "Pack", "version": "1", **info}))


def test_removed_catalog_block_is_rejected() -> None:
    with pytest.raises(ValidationError):
        DryvPack.model_validate(_pack(catalog={"purpose": "persistence"}))


def test_template_ownership_is_resource_level() -> None:
    pack = DryvPack.model_validate(_pack())
    assert isinstance(pack.templates["entity"], SelectionTemplateDefinition)

    scaffold = _pack()
    scaffold["templates"]["entity"]["ownership"] = "scaffold"  # type: ignore[index]
    with pytest.raises(ValidationError):
        DryvPack.model_validate(scaffold)


def _property_types_pack(provides: object) -> dict[str, object]:
    selections = {
        kind: {"subject": f"property.{kind}", "scope": "each"}
        for kind in ("union", "generic", "enum")
    }
    templates = {
        kind: {
            "$ref": f"#/selections/{kind}",
            "output": {"name": "$(subject.name.kebab)", "symbol": "$(subject.name.pascal)"},
        }
        for kind in ("union", "generic", "enum")
    }
    return _pack(selections=selections, templates=templates, provides=provides)


def test_property_types_slot_takes_one_template_per_property_kind() -> None:
    pack = DryvPack.model_validate(
        _property_types_pack(
            {
                "property.types": [{"$ref": "#/templates/union"}, {"$ref": "#/templates/generic"}],
                "property.enum.types": {"$ref": "#/templates/enum"},
            }
        )
    )

    assert [item.template.key for item in pack.provides["property.types"]] == ["union", "generic"]
    assert [item.template.key for item in pack.provides["property.enum.types"]] == ["enum"]


def test_property_types_slot_rejects_uncovered_or_repeated_kinds() -> None:
    with pytest.raises(ValidationError, match="subject_mismatch"):
        DryvPack.model_validate(
            _property_types_pack({"property.types": [{"$ref": "#/templates/enum"}]})
        )
    with pytest.raises(ValidationError, match="two templates"):
        DryvPack.model_validate(
            _property_types_pack(
                {"property.types": [{"$ref": "#/templates/union"}, {"$ref": "#/templates/union"}]}
            )
        )


def test_single_subject_slot_takes_one_template() -> None:
    with pytest.raises(ValidationError, match="takes one template"):
        DryvPack.model_validate(
            _property_types_pack(
                {
                    "property.enum.types": [
                        {"$ref": "#/templates/enum"},
                        {"$ref": "#/templates/enum"},
                    ]
                }
            )
        )


def test_pack_actions_cannot_depend_on_a_project_command_registry() -> None:
    with pytest.raises(ValidationError, match="command IDs are project-scoped"):
        DryvPack.model_validate(
            _pack(actions={"format": {"stage": "files", "commands": ["project-format"]}})
        )
