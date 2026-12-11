from __future__ import annotations

import pytest

from dryv.engine.contracts.engine import BinaryFile, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation.packs import DryvPack
from dryv.engine.modules.generation.packs import (
    PackDiscoveryError,
    PackSourceSafetyPolicy,
    ResolvedPackProvider,
    discover_pack_files,
)


def _pack(*, source: str = "templates") -> DryvPack:
    return DryvPack.model_validate(
        {
            "version": "dryv.pack/v1alpha1",
            "key": "example",
            "source": source,
            "info": {"title": "Example", "version": "1"},
            "plugins": [
                {"name": "jinja", "extensions": [".j2"]},
                {"name": "handlebars", "extensions": [".hbs"]},
            ],
            "selections": {
                "entities": {"subject": "schema", "scope": "each"},
            },
            "templates": {
                "entity": {
                    "$ref": "#/selections/entities",
                    "output": {"name": "$(subject.name.kebab)"},
                },
                "index": {
                    "exports": [{"$ref": "#/templates/entity"}],
                },
            },
        }
    )


def test_discovers_template_markers_rendered_and_raw_files() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/dryv.pack.yaml", content="manifest"),
            TextFile(
                path="packs/example/templates/src/{entity}/$(name).ts.j2",
                content="entity",
            ),
            TextFile(
                path="packs/example/templates/src/{entity}/metadata.json",
                content="{}",
            ),
            TextFile(
                path=("packs/example/templates/src/{entity}/$(subject.name.kebab)-entity.ts.j2"),
                content="entity-direct",
            ),
            TextFile(
                path="packs/example/templates/src/{index}/index.ts.hbs",
                content="index",
            ),
            TextFile(path="packs/example/templates/README.md", content="readme"),
            TextFile(path="packs/example/templates/package.json.j2", content="{}"),
        ]
    )

    result = discover_pack_files(workspace, pack_root="packs/example", pack=_pack())
    files = {item.source_relative_path: item for item in result.files}

    entity = files["src/{entity}/$(name).ts.j2"]
    assert entity.template_key == "entity"
    assert entity.mode == "rendered"
    assert entity.renderer == "jinja"
    assert entity.renderer_extension == ".j2"
    assert entity.static_output_path == "src/$(name).ts"

    metadata = files["src/{entity}/metadata.json"]
    assert metadata.template_key == "entity"
    assert metadata.mode == "raw"
    assert metadata.static_output_path == "src/metadata.json"

    direct_name = files["src/{entity}/$(subject.name.kebab)-entity.ts.j2"]
    assert direct_name.static_output_path == "src/$(subject.name.kebab)-entity.ts"

    index = files["src/{index}/index.ts.hbs"]
    assert index.template_key == "index"
    assert index.renderer == "handlebars"
    assert index.static_output_path == "src/index.ts"

    readme = files["README.md"]
    assert readme.template_key is None
    assert readme.mode == "raw"

    global_rendered = files["package.json.j2"]
    assert global_rendered.template_key is None
    assert global_rendered.mode == "rendered"
    assert global_rendered.static_output_path == "package.json"


def test_terminal_suffix_only_controls_renderer_detection() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/templates/{entity}/foo.j2.txt", content="raw"),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="index"),
        ]
    )

    result = discover_pack_files(workspace, pack_root="packs/example", pack=_pack())
    raw = next(item for item in result.files if item.source_relative_path.endswith("foo.j2.txt"))
    assert raw.mode == "raw"
    assert raw.renderer is None


def test_dynamic_directories_are_rejected() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(
                path=("packs/example/templates/{entity}/$(subject.name.kebab)/entity.ts.j2"),
                content="entity",
            ),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="index"),
        ]
    )

    with pytest.raises(PackDiscoveryError, match=r"output\.path"):
        discover_pack_files(workspace, pack_root="packs/example", pack=_pack())


def test_name_alias_requires_output_name() -> None:
    pack = DryvPack.model_validate(
        {
            "version": "dryv.pack/v1alpha1",
            "key": "example",
            "source": "templates",
            "info": {"title": "Example", "version": "1"},
            "plugins": [{"name": "jinja", "extensions": [".j2"]}],
            "selections": {"entities": {"subject": "schema", "scope": "each"}},
            "templates": {"entity": {"$ref": "#/selections/entities"}},
        }
    )
    workspace = VirtualWorkspace(
        files=[TextFile(path="packs/example/templates/{entity}/$(name).ts.j2", content="entity")]
    )

    with pytest.raises(PackDiscoveryError, match="unknown filename interpolation token"):
        discover_pack_files(workspace, pack_root="packs/example", pack=pack)


def test_unknown_template_marker_and_nested_markers_are_rejected() -> None:
    with pytest.raises(PackDiscoveryError, match="missing template"):
        discover_pack_files(
            VirtualWorkspace(
                files=[
                    TextFile(
                        path="packs/example/templates/{missing}/file.ts.j2",
                        content="x",
                    )
                ]
            ),
            pack_root="packs/example",
            pack=_pack(),
        )

    with pytest.raises(PackDiscoveryError, match="more than one template marker"):
        discover_pack_files(
            VirtualWorkspace(
                files=[
                    TextFile(
                        path="packs/example/templates/{entity}/{index}/file.ts.j2",
                        content="x",
                    )
                ]
            ),
            pack_root="packs/example",
            pack=_pack(),
        )


def test_one_template_key_cannot_have_multiple_marker_boundaries() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/templates/a/{entity}/a.ts.j2", content="a"),
            TextFile(path="packs/example/templates/b/{entity}/b.ts.j2", content="b"),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="index"),
        ]
    )

    with pytest.raises(PackDiscoveryError, match="multiple filesystem marker"):
        discover_pack_files(workspace, pack_root="packs/example", pack=_pack())


def test_rendered_binary_file_is_rejected() -> None:
    workspace = VirtualWorkspace(
        files=[
            BinaryFile(path="packs/example/templates/{entity}/entity.ts.j2", content=b"binary"),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="index"),
        ]
    )

    with pytest.raises(PackDiscoveryError, match="must be a text file"):
        discover_pack_files(workspace, pack_root="packs/example", pack=_pack())


def test_policy_limits_are_typed_and_configurable() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/templates/{entity}/entity.ts.j2", content="entity"),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="index"),
        ]
    )

    with pytest.raises(PackDiscoveryError, match="configured safety limit"):
        discover_pack_files(
            workspace,
            pack_root="packs/example",
            pack=_pack(),
            policy=PackSourceSafetyPolicy(max_file_bytes=2),
        )


def test_provider_advertised_extensions_are_used_when_requirement_omits_them() -> None:
    pack = DryvPack.model_validate(
        {
            "version": "dryv.pack/v1alpha1",
            "key": "example",
            "source": "templates",
            "info": {"title": "Example", "version": "1"},
            "plugins": [{"name": "jinja"}],
            "selections": {"entities": {"subject": "schema", "scope": "each"}},
            "templates": {"entity": {"$ref": "#/selections/entities"}},
        }
    )
    workspace = VirtualWorkspace(
        files=[TextFile(path="packs/example/templates/{entity}/entity.py.j2", content="x")]
    )

    result = discover_pack_files(
        workspace,
        pack_root="packs/example",
        pack=pack,
        providers={
            "jinja": ResolvedPackProvider(name="jinja", extensions=(".j2",)),
        },
    )

    assert result.files[0].mode == "rendered"
    assert result.files[0].renderer == "jinja"
    assert result.files[0].static_output_path == "entity.py"


def test_declared_extension_must_be_supported_by_resolved_provider() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/templates/{entity}/entity.ts.j2", content="entity"),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="index"),
        ]
    )

    with pytest.raises(PackDiscoveryError) as raised:
        discover_pack_files(
            workspace,
            pack_root="packs/example",
            pack=_pack(),
            providers={
                "jinja": ResolvedPackProvider(name="jinja", extensions=(".tmpl",)),
                "handlebars": ResolvedPackProvider(name="handlebars", extensions=(".hbs",)),
            },
        )
    assert raised.value.code == "pack.requirement.extension_unsupported"


def test_cross_language_template_filenames_are_renderer_neutral() -> None:
    workspace = VirtualWorkspace(
        files=[
            TextFile(path="packs/example/templates/{entity}/model.py.j2", content="py"),
            TextFile(path="packs/example/templates/{entity}/model.dart.hbs", content="dart"),
            TextFile(path="packs/example/templates/{entity}/model.rs.j2", content="rust"),
            TextFile(path="packs/example/templates/{index}/index.ts.hbs", content="ts"),
        ]
    )

    result = discover_pack_files(workspace, pack_root="packs/example", pack=_pack())
    by_source = {item.source_relative_path: item for item in result.files}

    assert by_source["{entity}/model.py.j2"].static_output_path == "model.py"
    assert by_source["{entity}/model.dart.hbs"].static_output_path == "model.dart"
    assert by_source["{entity}/model.rs.j2"].static_output_path == "model.rs"
    assert by_source["{index}/index.ts.hbs"].static_output_path == "index.ts"


def test_missing_source_root_is_rejected() -> None:
    with pytest.raises(PackDiscoveryError) as raised:
        discover_pack_files(
            VirtualWorkspace(files=[]),
            pack_root="packs/example",
            pack=_pack(),
        )
    assert raised.value.code == "pack.source.missing"
