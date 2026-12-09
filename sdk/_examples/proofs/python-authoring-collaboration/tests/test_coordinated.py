"""Independent full-project parity with the unchanged official TypeScript example."""

import json
import sys
from pathlib import Path

from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir
from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from tests.test_preview import REPO, ROOT, typescript_ir


def official_entrypoint(tmp_path: Path, filename: str) -> Path:
    """Run unchanged source in an isolated installed consumer project."""
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "name": "coordinated-parity",
                "type": "module",
                "dependencies": {"@dryvcode/author": "0.1.0"},
            }
        )
    )
    package = tmp_path / "node_modules/@dryvcode"
    package.mkdir(parents=True)
    (package / "author").symlink_to(
        REPO / "source/plugins/authoring/typescript/author", target_is_directory=True
    )
    entrypoint = tmp_path / filename
    entrypoint.write_bytes(
        (REPO / "sdk/_examples/projects/coordinated/contracts" / filename).read_bytes()
    )
    return entrypoint


def test_coordinated_project_matches_original_typescript(tmp_path: Path) -> None:
    captured = capture_author_entrypoint(
        str(ROOT / "coordinated_author.py"), python_executable=sys.executable
    )
    actual = compile_ir(captured.state)
    expected = typescript_ir(str(official_entrypoint(tmp_path, "main.ts")))
    assert actual.model_dump(by_alias=True, exclude_none=True) == expected.model_dump(
        by_alias=True, exclude_none=True
    )
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)


def test_reporting_matches_original_typescript(tmp_path: Path) -> None:
    actual = compile_ir(
        capture_author_entrypoint(
            str(ROOT / "coordinated_reporting.py"), python_executable=sys.executable
        ).state
    )
    expected = typescript_ir(str(official_entrypoint(tmp_path, "reporting.ts")))
    assert semantic_ir_digest(actual) == semantic_ir_digest(expected)
