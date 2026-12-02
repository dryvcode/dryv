from __future__ import annotations

from tests.support.paths import ENGINE_ROOT, SOURCE_ROOT

_MAX_LINES = 500


def _package_directories(root: str) -> set[str]:
    return {
        path.name
        for path in (SOURCE_ROOT / root).iterdir()
        if path.is_dir() and path.name != "__pycache__"
    }


def test_engine_uses_few_high_level_capability_folders() -> None:
    assert _package_directories("contracts") == {
        "authoring",
        "engine",
        "generation",
        "semantic",
    }
    assert _package_directories("modules") == {
        "authoring",
        "execution",
        "generation",
        "semantic",
    }


def test_tests_have_no_unowned_root_modules_or_placeholders() -> None:
    tests_root = ENGINE_ROOT / "tests"
    assert list(tests_root.glob("test_*.py")) == []
    assert list(tests_root.rglob(".gitkeep")) == []


def test_engine_python_modules_stay_bounded() -> None:
    offenders: list[str] = []
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > _MAX_LINES:
            offenders.append(f"{path.relative_to(SOURCE_ROOT)}: {line_count} lines")

    assert not offenders, (
        f"Engine Python modules must stay at or below {_MAX_LINES} lines. "
        "Split large modules by semantic responsibility:\n" + "\n".join(offenders)
    )


def test_semantic_roots_stay_thin() -> None:
    expected_roots = {
        SOURCE_ROOT / "contracts" / "semantic": {"__init__.py", "document.py"},
        SOURCE_ROOT / "modules" / "semantic" / "validation": {"__init__.py", "runtime.py"},
        SOURCE_ROOT / "modules" / "generation" / "planning": {
            "__init__.py",
            "models.py",
            "planner.py",
            "planning.py",
        },
    }

    for root, expected in expected_roots.items():
        actual = {path.name for path in root.glob("*.py")}
        assert actual == expected, (
            f"{root.relative_to(SOURCE_ROOT)} should stay a thin package root; "
            f"expected {sorted(expected)}, found {sorted(actual)}"
        )
