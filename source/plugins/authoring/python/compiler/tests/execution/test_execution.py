from __future__ import annotations

import sys
from pathlib import Path

import pytest

from dryv.compiler.modules.execution import (
    AuthorEntrypointError,
    EnvironmentStatus,
    capture_author_entrypoint,
    inspect_python_environment,
    load_author_entrypoint,
)
from dryv.compiler.modules.lowering import compile_ir


@pytest.mark.parametrize(
    "reference",
    (
        "dryv.engine.contracts.semantic:DryvIR",
        "dryv.author.modules.foundation.core:Declaration",
        "dryv.author.state:dataclass",
        "dryv.author.state:AuthorState.__class__",
    ),
)
def test_snapshot_type_resolution_is_restricted_to_authored_contracts(reference: str) -> None:
    from dryv.compiler.contracts.diagnostics import ProjectPythonError
    from dryv.compiler.modules.snapshot.decode import _resolve_type

    with pytest.raises(ProjectPythonError):
        _resolve_type(reference)


_APP = (
    "from dryv.author import dryv\n"
    "users = dryv.group('users')\n"
    "accounts = users.feature('Accounts')\n"
    "Email = accounts.property('email', dryv.Property.string.email())\n"
    "@accounts.schema('User')\n"
    "class User(dryv.Schema):\n"
    "    email = dryv.Field(Email)\n"
    "app = dryv.app('users').groups(users)\n"
)


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_one_module_level_app(tmp_path: Path) -> None:
    entrypoint = _write(tmp_path / "author.py", _APP)

    loaded = load_author_entrypoint(str(entrypoint))

    assert loaded.entrypoint == str(entrypoint.resolve())
    assert loaded.exported_names == ("app",)
    assert loaded.author.snapshot().key == "users"


def test_registration_origins_point_at_the_declaring_module(tmp_path: Path) -> None:
    module = _write(
        tmp_path / "users_domain.py",
        "from dryv.author import dryv\n"
        "\n"
        "users = dryv.group('users')\n"
        "Email = users.property('email', dryv.Property.string.email())\n"
        "@users.schema('User')\n"
        "class User(dryv.Schema):\n"
        "    email = dryv.Field(Email)\n",
    )
    entrypoint = _write(
        tmp_path / "author.py",
        "from dryv.author import dryv\nfrom users_domain import users\n\napp = dryv.app('users').groups(users)\n",
    )

    state = load_author_entrypoint(str(entrypoint)).author.snapshot()
    origins = {(item.registry, item.name): item.origin for item in state.declarations}

    assert state.info_origin is not None and state.info_origin.path == str(entrypoint)
    assert state.groups[0].origin is not None and state.groups[0].origin.line == 3
    email = origins[("primitives", "email")]
    user = origins[("schemas", "User")]
    assert email is not None and email.path == str(module) and email.line == 4
    assert user is not None and user.line == 5


def test_subprocess_capture_round_trips_identity_and_ownership(tmp_path: Path) -> None:
    captured = capture_author_entrypoint(str(_write(tmp_path / "author.py", _APP)))

    ir = compile_ir(captured.state)

    assert ir.schemas["users.User"].feature is not None
    assert ir.schemas["users.User"].feature.ref == "#/features/users.Accounts"
    assert ir.schemas["users.User"].fields["email"].ref == "#/properties/primitives/users.email"


def test_rejects_entrypoint_without_app(tmp_path: Path) -> None:
    entrypoint = _write(tmp_path / "author.py", "answer = 42\n")

    with pytest.raises(AuthorEntrypointError, match="did not expose"):
        load_author_entrypoint(str(entrypoint))


def test_rejects_multiple_independent_apps(tmp_path: Path) -> None:
    entrypoint = _write(
        tmp_path / "author.py",
        "from dryv.author import dryv\nfirst = dryv.app('first')\nsecond = dryv.app('second')\n",
    )

    with pytest.raises(AuthorEntrypointError, match="multiple independent"):
        load_author_entrypoint(str(entrypoint))


def test_environment_report_is_ready_for_valid_entrypoint(tmp_path: Path) -> None:
    entrypoint = _write(
        tmp_path / "author.py",
        "from dryv.author import dryv\napp = dryv.app('users')\n",
    )

    report = inspect_python_environment(str(entrypoint))

    assert report.status is EnvironmentStatus.READY
    assert report.entrypoint == str(entrypoint.resolve())
    assert report.author_version


def test_project_interpreter_discovery_preserves_virtualenv_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    from dryv.compiler.modules.execution.project import discover_project_python

    monkeypatch.delenv("DRYV_PROJECT_PYTHON", raising=False)
    entrypoint = _write(tmp_path / "author.py", _APP)
    executable = tmp_path / ".venv" / "bin" / "python"
    executable.parent.mkdir(parents=True)
    executable.symlink_to(Path(sys.executable).resolve())
    assert discover_project_python(str(entrypoint)) == str(executable.absolute())


def test_distinct_environments_sharing_a_python_binary_do_not_inherit_compiler_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    from dryv.compiler.modules.execution.project import _child_environment

    executable = tmp_path / "project" / "bin" / "python"
    executable.parent.mkdir(parents=True)
    executable.symlink_to(Path(sys.executable).resolve())
    monkeypatch.setenv("PYTHONPATH", "compiler-only-source")
    environment = _child_environment(str(executable))
    assert environment.get("PYTHONPATH") is None


@pytest.mark.parametrize(
    ("line", "expected"),
    (
        (
            "broken = Property.string()",
            "NameError: name 'Property' is not defined (use dryv.Property",
        ),
        (
            "broken = dryv.operation().output(dryv.Schema)",
            "pass them to the operation: dryv.Operation(input=InputSchema, output=OutputSchema)",
        ),
        ("broken = (", "SyntaxError: '(' was never closed"),
    ),
)
def test_authoring_mistakes_name_the_authored_line(
    tmp_path: Path, line: str, expected: str
) -> None:
    from dryv.compiler.contracts.diagnostics import ProjectPythonError

    module = _write(tmp_path / "broken.py", f"from dryv.author import dryv\n{line}\n")
    entrypoint = _write(tmp_path / "author.py", "import broken\n")

    with pytest.raises(ProjectPythonError) as failure:
        capture_author_entrypoint(str(entrypoint), python_executable=sys.executable)

    assert (failure.value.path, failure.value.line) == (str(module), 2)
    assert str(failure.value).startswith(f"{module}:2: ")
    assert expected in str(failure.value)


def test_deferred_failures_name_the_declaration(tmp_path: Path) -> None:
    from dryv.compiler.contracts.diagnostics import ProjectPythonError

    entrypoint = _write(
        tmp_path / "author.py",
        _APP.replace("Field(Email)", "Field(lambda: Email)"),
    )

    with pytest.raises(ProjectPythonError) as failure:
        capture_author_entrypoint(str(entrypoint), python_executable=sys.executable)

    assert failure.value.path == str(entrypoint)
    assert failure.value.line is not None
    assert "takes a registered property or a Schema class" in str(failure.value)
