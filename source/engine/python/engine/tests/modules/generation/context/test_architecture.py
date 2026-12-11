from __future__ import annotations

from tests.support.paths import SOURCE_ROOT

_CONTEXT_PATHS = (
    SOURCE_ROOT / "contracts" / "generation" / "context",
    SOURCE_ROOT / "modules" / "generation" / "context",
)
_FORBIDDEN = (
    "dict[str, object]",
    "dict[str, Any]",
    "Mapping[str, object]",
    "Mapping[str, Any]",
    "# type: ignore",
    "cast(",
)


def test_context_architecture_has_no_generic_domain_bags_or_typing_escapes() -> None:
    offenders: list[str] = []

    for root in _CONTEXT_PATHS:
        for path in sorted(root.rglob("*.py")):
            content = path.read_text(encoding="utf-8")
            for token in _FORBIDDEN:
                if token in content:
                    offenders.append(f"{path.relative_to(SOURCE_ROOT)}: {token}")

    assert offenders == []


def test_context_contracts_do_not_import_planner_models() -> None:
    offenders: list[str] = []

    for path in sorted((SOURCE_ROOT / "contracts" / "generation" / "context").rglob("*.py")):
        content = path.read_text(encoding="utf-8")
        if "dryv.engine.modules.generation.planning" in content:
            offenders.append(str(path.relative_to(SOURCE_ROOT)))

    assert offenders == []


def test_context_modules_do_not_create_a_context_ir_document() -> None:
    names = {path.name for root in _CONTEXT_PATHS for path in root.rglob("*.py")}

    assert "document.py" not in names
    assert "context_ir.py" not in names
