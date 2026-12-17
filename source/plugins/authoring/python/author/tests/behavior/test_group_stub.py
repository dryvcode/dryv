"""`group.pyi` types every public method of a group as a callable attribute; keep it complete."""

import ast
from pathlib import Path

from dryv.author.modules.composition import group as module

_PUBLIC = {"Group", "Feature", "_Declarations"}


def _methods(tree: ast.Module) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name in _PUBLIC:
            names: set[str] = set()
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and not item.name.startswith("_"):
                    names.add(item.name)
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    names.add(item.target.id)
            found[node.name] = names
    return found


def test_the_stub_declares_every_public_name_of_the_module() -> None:
    source = Path(module.__file__)
    actual = _methods(ast.parse(source.read_text()))
    stub = _methods(ast.parse(source.with_suffix(".pyi").read_text()))
    for name, names in actual.items():
        assert names <= stub[name], (name, sorted(names - stub[name]))
