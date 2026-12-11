from __future__ import annotations

from pathlib import Path

import pytest

from dryv.engine.contracts.engine import BinaryFile, EngineProject, TextFile, VirtualWorkspace
from dryv.engine.contracts.generation import DryvExample
from dryv.engine.contracts.generation.packs import DryvPack, SelectionTemplateDefinition
from dryv.engine.contracts.generation.usage import DryvUsage
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.loading import (
    DocumentFamily,
    DocumentFormat,
    DocumentValidationError,
    InvalidDocumentError,
    UnsupportedDocumentError,
    UnsupportedDocumentFormatError,
    WorkspaceResourceNotFoundError,
    WorkspaceResourceTypeError,
    load,
    load_project_entrypoint,
    load_workspace_document,
    loads,
    read_workspace_text,
)

_VALID_IR_YAML = """\
version: dryv.ir/v1alpha1
key: loader-test
info:
  title: Loader Test
  version: v1
"""

_VALID_IR_JSON = """\
{
  "version": "dryv.ir/v1alpha1",
  "key": "loader-test",
  "info": {
    "title": "Loader Test",
    "version": "v1"
  }
}
"""

_VALID_PACK_YAML = """\
version: dryv.pack/v1alpha1
key: types
source: templates
info:
  title: Types
  version: 1.0.0
plugins:
  - name: jinja
    extensions: [.j2]
inputs:
  package_name:
    type: string
    required: true
selections:
  schemas:
    subject: schema
    scope: each
templates:
  schema:
    $ref: '#/selections/schemas'
    output:
      symbol: $(subject.name.pascal)
"""

_VALID_EXAMPLE_YAML = """\
version: dryv.example/v1alpha1
sources:
  authoring:
    ir: { type: ir, path: dryv.ir.yaml }
  packs:
    local: { path: packs }
actions:
  format:
    stage: files
    commands:
      - run: [bun, x, prettier, --write, $(files)]
    $options:
      commands:
        -
          - run: [pnpm, dlx, prettier, --write, $(files)]
destinations:
  generated:
    path: src/generated
    actions:
      - $ref: '#/actions/format'
authoring:
  source: { $ref: '#/sources/authoring/ir' }
packs:
  types:
    source:
      $ref: '#/sources/packs/local'
      path: types
    destination: { $ref: '#/destinations/generated' }
"""

_VALID_USAGE_YAML = """\
version: dryv/v1alpha1
sources:
  authoring:
    ir: { type: ir, path: dryv.ir.yaml }
  packs:
    local: { path: packs }
destinations:
  generated: { path: src/generated }
authoring:
  source: { $ref: '#/sources/authoring/ir' }
packs:
  types:
    source:
      $ref: '#/sources/packs/local'
      path: types
    destination: { $ref: '#/destinations/generated' }
    inputs:
      package_name: example.types
"""


def test_loads_yaml_returns_typed_ir() -> None:
    document = loads(_VALID_IR_YAML, format=DocumentFormat.YAML)

    assert isinstance(document, DryvIR)
    assert document.key == "loader-test"


def test_loads_json_returns_typed_ir() -> None:
    document = loads(_VALID_IR_JSON, format=DocumentFormat.JSON)

    assert isinstance(document, DryvIR)
    assert document.info.title == "Loader Test"


def test_loads_yaml_returns_typed_pack() -> None:
    document = loads(_VALID_PACK_YAML, format=DocumentFormat.YAML)

    assert isinstance(document, DryvPack)
    assert document.key == "types"
    assert document.source == "templates"
    assert document.inputs["package_name"].required is True
    template = document.templates["schema"]
    assert isinstance(template, SelectionTemplateDefinition)
    assert template.selection.key == "schemas"


def test_loads_yaml_returns_typed_usage() -> None:
    document = loads(_VALID_USAGE_YAML, format=DocumentFormat.YAML)

    assert isinstance(document, DryvUsage)
    assert document.packs["types"].inputs["package_name"] == "example.types"


def test_loads_yaml_returns_typed_example() -> None:
    document = loads(_VALID_EXAMPLE_YAML, format=DocumentFormat.YAML)

    assert isinstance(document, DryvExample)
    command = document.materialize_usage().actions.files["format"].commands[0]
    assert not isinstance(command, str)
    assert command.run[0] == "bun"
    selected = document.materialize_usage({"#/actions/format/commands": 1})
    command = selected.actions.files["format"].commands[0]
    assert not isinstance(command, str)
    assert command.run[0] == "pnpm"


def test_loads_rejects_old_usage_version() -> None:
    with pytest.raises(UnsupportedDocumentError):
        loads(
            _VALID_USAGE_YAML.replace("dryv/v1alpha1", "dryv.usage/v1alpha1"),
            format=DocumentFormat.YAML,
        )


def test_load_infers_yaml_from_path(tmp_path: Path) -> None:
    path = tmp_path / "dryv.ir.yaml"
    path.write_text(_VALID_IR_YAML, encoding="utf-8")

    document = load(path)

    assert isinstance(document, DryvIR)


def test_loads_project_entrypoint_from_virtual_workspace() -> None:
    project = EngineProject(
        workspace=VirtualWorkspace(
            files=[
                TextFile(path="dryv.yaml", content=_VALID_USAGE_YAML),
                TextFile(path="dryv.ir.yaml", content=_VALID_IR_YAML),
            ]
        )
    )

    document = load_project_entrypoint(project)

    assert isinstance(document, DryvUsage)


def test_loads_named_document_from_virtual_workspace() -> None:
    workspace = VirtualWorkspace(
        files=[TextFile(path="definitions/dryv.ir.yaml", content=_VALID_IR_YAML)]
    )

    document = load_workspace_document(workspace, "definitions/dryv.ir.yaml")

    assert isinstance(document, DryvIR)


def test_workspace_text_reader_rejects_missing_resource() -> None:
    workspace = VirtualWorkspace(files=[])

    with pytest.raises(WorkspaceResourceNotFoundError):
        read_workspace_text(workspace, "dryv.yaml")


def test_workspace_document_rejects_binary_resource() -> None:
    workspace = VirtualWorkspace(files=[BinaryFile(path="dryv.yaml", content=b"not text")])

    with pytest.raises(WorkspaceResourceTypeError):
        load_workspace_document(workspace, "dryv.yaml")


def test_rejects_non_object_document_root() -> None:
    with pytest.raises(InvalidDocumentError):
        loads("- one\n- two\n", format=DocumentFormat.YAML)


def test_rejects_unknown_ir_fields() -> None:
    content = _VALID_IR_YAML + "unexpected: true\n"

    with pytest.raises(DocumentValidationError):
        loads(content, format=DocumentFormat.YAML)


def test_rejects_removed_pack_syntax() -> None:
    removed = _VALID_PACK_YAML.replace(
        "    subject: schema\n    scope: each\n",
        "    from: schemas\n",
    )

    with pytest.raises(DocumentValidationError):
        loads(removed, format=DocumentFormat.YAML)


def test_rejects_unknown_pack_version_as_known_family() -> None:
    content = "version: dryv.pack/v9\n"

    with pytest.raises(UnsupportedDocumentError) as raised:
        loads(content, format=DocumentFormat.YAML)

    assert raised.value.family is DocumentFamily.PACK
    assert raised.value.contract_available is True


def test_rejects_unknown_example_version_as_known_family() -> None:
    content = "version: dryv.example/v9\n"

    with pytest.raises(UnsupportedDocumentError) as raised:
        loads(content, format=DocumentFormat.YAML)

    assert raised.value.family is DocumentFamily.EXAMPLE
    assert raised.value.contract_available is True


def test_rejects_unknown_file_format(tmp_path: Path) -> None:
    path = tmp_path / "dryv.toml"
    path.write_text("version = 'dryv.ir/v1alpha1'\n", encoding="utf-8")

    with pytest.raises(UnsupportedDocumentFormatError):
        load(path)


def test_large_documents_are_parsed_once_and_share_one_typed_ir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dryv.engine.modules.semantic.loading import loader, parsing
    from dryv.engine.modules.semantic.loading.types import DocumentFormat

    parsed: list[str] = []
    real = parsing.parse_text

    def counting(content: str, format: DocumentFormat) -> object:
        parsed.append(content)
        return real(content, format)

    monkeypatch.setattr(loader, "parse_text", counting)
    monkeypatch.setattr(loader, "_payload_cache", [])
    monkeypatch.setattr(loader, "_ir_cache", [])
    filler = "".join(f"# {index}\n" for index in range(20000))
    text = (
        "version: dryv.ir/v1alpha1\nkey: big\ninfo: {title: Big, version: '1'}\n"
        "groups:\n  core: {description: first}\n" + filler
    )
    assert len(text) > loader._PAYLOAD_CACHE_MIN_CHARS

    first = loader.loads(text, format=DocumentFormat.YAML)
    second = loader.loads(text, format=DocumentFormat.YAML)
    assert len(parsed) == 1
    # The same text object gives the same frozen IR, so validation and the identity-keyed caches run once.
    assert first is second

    # Another text object is parsed again (and is a different IR), and small documents are never kept.
    changed = loader.loads(text + "# changed\n", format=DocumentFormat.YAML)
    assert changed is not first
    assert len(parsed) == 2
    small = "version: dryv.ir/v1alpha1\nkey: s\ninfo: {title: S, version: '1'}\n"
    loader.loads(small, format=DocumentFormat.YAML)
    loader.loads(small, format=DocumentFormat.YAML)
    assert len(parsed) == 4
