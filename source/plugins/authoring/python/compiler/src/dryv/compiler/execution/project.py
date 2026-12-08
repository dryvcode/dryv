from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import dryv.author
from dryv.author import state as author_state
from dryv.author.state import AuthorState, DeclarationIdentity


class ProjectPythonError(RuntimeError):
    """Raised when the project Python environment cannot execute authored source."""


@dataclass(frozen=True, slots=True)
class CapturedAuthor:
    state: AuthorState
    author_version: str
    author_representation: str
    python_executable: str


def _project_root(entrypoint: Path) -> Path:
    for candidate in (entrypoint.parent, *entrypoint.parents):
        if any((candidate / marker).exists() for marker in ("dryv.yaml", "pyproject.toml", ".git")):
            return candidate
    return entrypoint.parent


def _venv_python(root: Path, name: str) -> Path | None:
    unix = root / name / "bin" / "python"
    windows = root / name / "Scripts" / "python.exe"
    if unix.is_file():
        return unix
    if windows.is_file():
        return windows
    return None


def discover_project_python(entrypoint: str) -> str:
    path = Path(entrypoint).expanduser().resolve()
    root = _project_root(path)

    explicit = os.environ.get("DRYV_PROJECT_PYTHON")
    if explicit:
        explicit_candidate = Path(explicit).expanduser().resolve()
        if explicit_candidate.is_file():
            return str(explicit_candidate)
        raise ProjectPythonError(f"DRYV_PROJECT_PYTHON does not exist: {explicit_candidate}")

    for name in (".venv", "venv"):
        project_candidate = _venv_python(root, name)
        if project_candidate is not None:
            return str(project_candidate.resolve())

    active_venv = os.environ.get("VIRTUAL_ENV")
    if active_venv:
        active_candidate = _venv_python(Path(active_venv).parent, Path(active_venv).name)
        if active_candidate is not None:
            return str(active_candidate.resolve())

    return sys.executable


def _child_environment(executable: str) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONHOME", None)
    env["PYTHONNOUSERSITE"] = "1"

    if Path(executable).resolve() == Path(sys.executable).resolve():
        author_file = dryv.author.__file__
        if author_file is not None:
            author_root = str(Path(author_file).resolve().parents[2])
            current = env.get("PYTHONPATH")
            env["PYTHONPATH"] = os.pathsep.join((author_root, current)) if current else author_root
    else:
        env.pop("PYTHONPATH", None)

    return env


def inspect_project_python(entrypoint: str) -> dict[str, str | None]:
    path = Path(entrypoint).expanduser().resolve()
    executable = discover_project_python(entrypoint)
    script = (
        "import json,sys; "
        "from dryv.author import AUTHOR_REPRESENTATION_VERSION,__version__; "
        "print(json.dumps({'pythonVersion':'.'.join(map(str,sys.version_info[:3])),"
        "'authorVersion':__version__,'authorRepresentation':AUTHOR_REPRESENTATION_VERSION},"
        "sort_keys=True,separators=(',',':')))"
    )
    completed = subprocess.run(
        [executable, "-c", script],
        cwd=_project_root(path),
        env=_child_environment(executable),
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    if completed.returncode != 0:
        detail = (
            completed.stderr.strip() or completed.stdout.strip() or "project Python probe failed"
        )
        raise ProjectPythonError(detail)
    try:
        value = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ProjectPythonError("project Python returned an invalid environment report") from exc
    if not isinstance(value, dict):
        raise ProjectPythonError("project Python returned an invalid environment report")
    return {
        "pythonExecutable": executable,
        "pythonVersion": str(value.get("pythonVersion", "")),
        "authorVersion": str(value.get("authorVersion", "")),
        "authorRepresentation": str(value.get("authorRepresentation", "")),
        "projectRoot": str(_project_root(path)),
        "virtualEnvironment": str(Path(executable).parent.parent)
        if ".venv" in Path(executable).parts
        else None,
    }


def _resolve_type(reference: str) -> type[Any]:
    module_name, separator, qualname = reference.partition(":")
    if not separator or module_name != author_state.__name__ or "." in qualname:
        raise ProjectPythonError(f"unsupported author snapshot type {reference!r}")
    value: Any = vars(author_state).get(qualname)
    if (
        not isinstance(value, type)
        or value.__module__ != module_name
        or not (is_dataclass(value) or issubclass(value, Enum))
    ):
        raise ProjectPythonError(f"author snapshot type {reference!r} is not a class")
    return value


def _decode_dataclass(cls: type[Any], raw_fields: dict[str, Any]) -> Any:
    dataclass_fields = {item.name: item for item in fields(cls)}
    if set(raw_fields) != set(dataclass_fields):
        raise ProjectPythonError(f"author snapshot fields do not match {cls.__name__}")

    decoded = {name: _decode(raw_fields[name]) for name in raw_fields}
    instance = cls(
        **{name: decoded[name] for name, definition in dataclass_fields.items() if definition.init}
    )

    for name, definition in dataclass_fields.items():
        if definition.init:
            continue
        if getattr(instance, name) != decoded[name]:
            raise ProjectPythonError(
                f"author snapshot derived field {cls.__name__}.{name} does not match its canonical value"
            )
    return instance


_IDENTITIES: dict[int, DeclarationIdentity] = {}
"""Per-capture identity table: equal ``$identity`` numbers decode to one shared identity."""


def _decode(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if not isinstance(value, dict):
        return value
    if "$tuple" in value:
        items = value["$tuple"]
        if not isinstance(items, list):
            raise ProjectPythonError("invalid tuple in author snapshot")
        return tuple(_decode(item) for item in items)
    if "$dict" in value:
        entries = value["$dict"]
        if not isinstance(entries, list):
            raise ProjectPythonError("invalid mapping in author snapshot")
        result: dict[Any, Any] = {}
        for pair in entries:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ProjectPythonError("invalid mapping entry in author snapshot")
            result[_decode(pair[0])] = _decode(pair[1])
        return result
    if "$identity" in value:
        number = value["$identity"]
        if not isinstance(number, int):
            raise ProjectPythonError("invalid declaration identity in author snapshot")
        return _IDENTITIES.setdefault(number, DeclarationIdentity(str(value.get("$label", ""))))
    if "$enum" in value:
        enum_type = _resolve_type(str(value["$enum"]))
        if not issubclass(enum_type, Enum):
            raise ProjectPythonError("author snapshot enum marker did not resolve to an Enum")
        return enum_type(_decode(value.get("$value")))
    if "$type" in value:
        cls = _resolve_type(str(value["$type"]))
        if not is_dataclass(cls):
            raise ProjectPythonError("author snapshot type is not a supported dataclass")
        raw_fields = value.get("$fields")
        if not isinstance(raw_fields, dict):
            raise ProjectPythonError("author snapshot dataclass fields are invalid")
        return _decode_dataclass(cls, raw_fields)
    return {key: _decode(item) for key, item in value.items()}


def capture_author_entrypoint(
    entrypoint: str, *, python_executable: str | None = None
) -> CapturedAuthor:
    path = Path(entrypoint).expanduser().resolve()
    if not path.is_file():
        raise ProjectPythonError(f"authoring entrypoint does not exist: {path}")
    executable = python_executable or discover_project_python(entrypoint)
    bootstrap = Path(__file__).with_name("bootstrap.py")
    completed = subprocess.run(
        [executable, str(bootstrap), str(path)],
        cwd=_project_root(path),
        env=_child_environment(executable),
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )
    if completed.returncode != 0:
        detail = (
            completed.stderr.strip() or completed.stdout.strip() or "authoring execution failed"
        )
        raise ProjectPythonError(detail)
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ProjectPythonError("project authoring bootstrap returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise ProjectPythonError("project authoring bootstrap returned an invalid payload")
    _IDENTITIES.clear()
    state = _decode(payload.get("state"))
    if not isinstance(state, AuthorState):
        raise ProjectPythonError("project authoring bootstrap did not return AuthorState")
    return CapturedAuthor(
        state=state,
        author_version=str(payload.get("authorVersion", "")),
        author_representation=str(payload.get("authorRepresentation", "")),
        python_executable=executable,
    )
