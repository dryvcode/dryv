from __future__ import annotations

import sys
from pathlib import Path

import pytest
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.support.compilation import typescript_example


@pytest.mark.parametrize("name", ["advanced", "reporting", "approval", "interaction"])
def test_capability_examples_compile_through_real_subprocess(name: str) -> None:
    import sys
    from pathlib import Path

    from dryv.compiler.modules.execution.project import capture_author_entrypoint
    from dryv.engine.modules.semantic.validation import validate_runtime_ir

    path = Path(__file__).resolve().parents[2] / f"{name}_author.py"
    state = capture_author_entrypoint(str(path), python_executable=sys.executable).state
    actual = compile_ir(state)
    assert validate_runtime_ir(actual).valid
    repeated = capture_author_entrypoint(str(path), python_executable=sys.executable).state
    assert semantic_ir_digest(actual) == semantic_ir_digest(compile_ir(repeated))


def test_omitted_null_and_literal_defaults_match_typescript_and_subprocess(tmp_path: Path) -> None:
    import sys

    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    source = tmp_path / "author.py"
    source.write_text(
        "from dryv.author import dryv\n"
        "domain = dryv.group('defaults')\n"
        "Text = domain.property('Text', dryv.Property.string())\n"
        "@domain.schema('Entry')\n"
        "class Entry(dryv.Schema):\n"
        "    omitted = dryv.Field(Text).nullable()\n"
        "    explicit = dryv.Field(Text).nullable().default(None)\n"
        "    literal = dryv.Field(Text).default('fallback')\n"
        "app = dryv.App('defaults').groups(domain)\n"
    )
    actual = compile_ir(
        capture_author_entrypoint(str(source), python_executable=sys.executable).state
    )
    parity = tmp_path / "typescript"
    parity.mkdir()
    expected = typescript_example(parity, "defaults")
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
    fields = actual.schemas["defaults.Entry"].fields
    assert fields["omitted"].default is None
    explicit = fields["explicit"].default
    from dryv.engine.contracts.semantic.foundation.common import CanonicalValue

    assert isinstance(explicit, CanonicalValue) and explicit.root is None
    serialized = fields["explicit"].model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "default" in serialized and serialized["default"] is None


def test_lookup_example_survives_project_interpreter_capture(tmp_path: Path) -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    from tests.support.compilation import ROOT

    captured = capture_author_entrypoint(
        str(ROOT / "lookup_author.py"), python_executable=sys.executable
    )
    actual = compile_ir(captured.state)
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "readbinding")
    )
    assert actual.schemas["readbinding.ItemResult"].from_query is not None
    assert not actual.schemas["readbinding.ItemResult"].fields


def test_choice_example_compiles_in_the_project_interpreter(tmp_path: Path) -> None:
    from dryv.compiler.modules.execution.project import capture_author_entrypoint

    from tests.support.compilation import ROOT

    actual = compile_ir(
        capture_author_entrypoint(
            str(ROOT / "choice_author.py"), python_executable=sys.executable
        ).state
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(
        typescript_example(tmp_path, "uniontypes")
    )
