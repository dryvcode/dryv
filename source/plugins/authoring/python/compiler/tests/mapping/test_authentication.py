"""Scoped requirements compile through project Python to existing canonical access flags."""

import sys
from pathlib import Path

from dryv.engine.modules.semantic.serialization import semantic_ir_digest

from dryv.compiler.modules.execution.project import capture_author_entrypoint
from dryv.compiler.modules.lowering import compile_ir

SCOPED = """from dryv.author import dryv
api = dryv.Group("api")
public = dryv.Group("public").authenticated(False)
Read = api.operation("Read", dryv.Operation())
Register = api.operation("Register", dryv.Operation().authenticated(False))
Health = public.operation("Health", dryv.Operation())
Admin = public.operation("Admin", dryv.Operation().authenticated())
app = dryv.App("service").groups(api, public).authenticated().provides(Read, Register, Health, Admin)
"""
EXPLICIT = """from dryv.author import dryv
api = dryv.Group("api")
public = dryv.Group("public")
Read = api.operation("Read", dryv.Operation().authenticated())
Register = api.operation("Register", dryv.Operation().authenticated(False))
Health = public.operation("Health", dryv.Operation().authenticated(False))
Admin = public.operation("Admin", dryv.Operation().authenticated())
app = dryv.App("service").groups(api, public).provides(Read, Register, Health, Admin)
"""


def test_subprocess_defaults_match_independent_explicit_requirements(tmp_path: Path) -> None:
    scoped, explicit = tmp_path / "scoped.py", tmp_path / "explicit.py"
    scoped.write_text(SCOPED)
    explicit.write_text(EXPLICIT)
    first = compile_ir(
        capture_author_entrypoint(str(scoped), python_executable=sys.executable).state
    )
    second = compile_ir(
        capture_author_entrypoint(str(explicit), python_executable=sys.executable).state
    )
    assert first == second
    assert semantic_ir_digest(first) == semantic_ir_digest(second)
    assert {
        name: operation.access.authenticated for name, operation in first.operations.items()
    } == {
        "api.Read": True,
        "api.Register": False,
        "public.Health": False,
        "public.Admin": True,
    }
