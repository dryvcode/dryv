from __future__ import annotations

from tests.support.paths import ENGINE_ROOT


def test_python_sources_have_no_merge_conflict_markers() -> None:
    markers = ("<" * 7, "=" * 7, ">" * 7)
    conflicts: list[str] = []

    for directory in (ENGINE_ROOT / "src", ENGINE_ROOT / "tests"):
        for path in sorted(directory.rglob("*.py")):
            content = path.read_text(encoding="utf-8")
            if any(marker in content for marker in markers):
                conflicts.append(path.relative_to(ENGINE_ROOT).as_posix())

    assert not conflicts, "unresolved merge conflict markers found in: " + ", ".join(conflicts)
