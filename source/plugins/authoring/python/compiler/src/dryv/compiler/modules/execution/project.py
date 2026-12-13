from __future__ import annotations

import json
import os
import subprocess
import sys
from importlib.resources import as_file, files
from pathlib import Path

import dryv.author

from dryv.compiler.contracts.diagnostics import ProjectPythonError as ProjectPythonError
from dryv.compiler.contracts.execution import CapturedAuthor as CapturedAuthor
from dryv.compiler.contracts.execution import EnvironmentProbe
from dryv.compiler.modules.snapshot.decode import parse_capture_payload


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
        explicit_candidate = Path(explicit).expanduser().absolute()
        if explicit_candidate.is_file():
            return str(explicit_candidate)
        raise ProjectPythonError(f"DRYV_PROJECT_PYTHON does not exist: {explicit_candidate}")

    for name in (".venv", "venv"):
        project_candidate = _venv_python(root, name)
        if project_candidate is not None:
            return str(project_candidate.absolute())

    active_venv = os.environ.get("VIRTUAL_ENV")
    if active_venv:
        active_candidate = _venv_python(Path(active_venv).parent, Path(active_venv).name)
        if active_candidate is not None:
            return str(active_candidate.absolute())

    return sys.executable


def _child_environment(executable: str) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONHOME", None)
    env["PYTHONNOUSERSITE"] = "1"

    if os.path.normcase(os.path.abspath(executable)) == os.path.normcase(
        os.path.abspath(sys.executable)
    ):
        author_file = dryv.author.__file__
        if author_file is not None:
            author_root = str(Path(author_file).resolve().parents[2])
            current = env.get("PYTHONPATH")
            env["PYTHONPATH"] = os.pathsep.join((author_root, current)) if current else author_root
    else:
        env.pop("PYTHONPATH", None)

    return env


def inspect_project_python(entrypoint: str) -> EnvironmentProbe:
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
    fields = ("pythonVersion", "authorVersion", "authorRepresentation")
    if any(not isinstance(value.get(name), str) for name in fields):
        raise ProjectPythonError("project Python returned invalid environment field types")
    return EnvironmentProbe(
        python_executable=executable,
        python_version=value["pythonVersion"],
        author_version=value["authorVersion"],
        author_representation=value["authorRepresentation"],
        project_root=str(_project_root(path)),
        virtual_environment=str(Path(executable).parent.parent)
        if ".venv" in Path(executable).parts
        else None,
    )


def _capture_failure(detail: str) -> ProjectPythonError:
    """Read the bootstrap's located report; other stderr output is kept as the message."""

    _, marker, report = detail.splitlines()[-1].partition("DRYV_AUTHORING_ERROR ")
    if not marker:
        return ProjectPythonError(detail)
    value = json.loads(report)
    return ProjectPythonError(value["message"], path=value["path"], line=value["line"])


def capture_author_entrypoint(
    entrypoint: str, *, python_executable: str | None = None
) -> CapturedAuthor:
    path = Path(entrypoint).expanduser().resolve()
    if not path.is_file():
        raise ProjectPythonError(f"authoring entrypoint does not exist: {path}")
    executable = python_executable or discover_project_python(entrypoint)
    resource = files("dryv.compiler.resources").joinpath("bootstrap.py")
    with as_file(resource) as bootstrap:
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
        raise _capture_failure(detail)
    return parse_capture_payload(completed.stdout, executable)
