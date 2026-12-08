#!/usr/bin/env python3
"""Verify independently installed wheels sharing the native dryv namespace."""

from __future__ import annotations

import os
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Package:
    distribution: str
    project: str
    module: str
    executable: str | None = None


PACKAGES = (
    Package("dryv", "source/engine/python/engine", "dryv.engine"),
    Package("dryv-author", "source/plugins/authoring/python/author", "dryv.author"),
    Package(
        "dryv-compiler",
        "source/plugins/authoring/python/compiler",
        "dryv.compiler",
        "dryv-py",
    ),
    Package("dryv-api", "source/engine/python/api", "dryv.api", "dryv-api"),
    Package(
        "dryv-jinja",
        "source/plugins/templating/jinja",
        "dryv.templating.jinja",
        "dryv-jinja",
    ),
)


def run(*command: str, cwd: Path) -> None:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONHOME", None)
    subprocess.run(command, cwd=cwd, env=environment, check=True)


def verify() -> None:
    with tempfile.TemporaryDirectory(prefix="dryv-python-packages-") as directory:
        temporary = Path(directory)
        output = temporary / "wheels"
        wheels: dict[str, Path] = {}
        owned: set[str] = set()
        for package in PACKAGES:
            run(
                "uv",
                "build",
                "--project",
                str(ROOT / package.project),
                "--out-dir",
                str(output),
                cwd=temporary,
            )
            wheel = next(output.glob(package.distribution.replace("-", "_") + "-*.whl"))
            wheels[package.distribution] = wheel
            with zipfile.ZipFile(wheel) as archive:
                names = set(archive.namelist())
                module_path = package.module.replace(".", "/")
                assert module_path + "/__init__.py" in names, wheel
                assert module_path + "/py.typed" in names, wheel
                assert "dryv/__init__.py" not in names, wheel
                assert "dryv/templating/__init__.py" not in names, wheel
                namespace_files = {name for name in names if name.startswith("dryv/")}
                assert all(
                    name.startswith(module_path + "/") for name in namespace_files
                ), wheel
                assert not owned.intersection(namespace_files), wheel
                owned.update(namespace_files)

        scenarios = (
            ("author", ("dryv-author",)),
            ("compiler", ("dryv-author", "dryv-compiler")),
            ("engine", ("dryv",)),
            ("api-jinja", ("dryv", "dryv-api", "dryv-jinja")),
            ("all", tuple(package.distribution for package in PACKAGES)),
        )
        for name, distributions in scenarios:
            environment = temporary / name
            run("uv", "venv", str(environment), cwd=temporary)
            python = environment / (
                "Scripts/python.exe" if os.name == "nt" else "bin/python"
            )
            run(
                "uv",
                "pip",
                "install",
                "--python",
                str(python),
                *(str(wheels[item]) for item in distributions),
                cwd=temporary,
            )
            assertions = ["import dryv; assert dryv.__file__ is None"]
            for package in PACKAGES:
                if package.distribution not in distributions:
                    continue
                assertions.append(f"import {package.module}")
                if package.executable:
                    run(
                        str(python.parent / package.executable), "--help", cwd=temporary
                    )
            if "dryv" in distributions:
                assertions.append(
                    "from dryv.engine.resources.canonical_ir import load_canonical_ir_scenario; "
                    "assert load_canonical_ir_scenario().ir.key"
                )
            else:
                assertions.append(
                    "import importlib.util; assert importlib.util.find_spec('dryv.engine') is None"
                )
            if "dryv-compiler" in distributions:
                source = temporary / "author.py"
                source.write_text(
                    "from dryv.author import dryv\napp = dryv.app('wheel-test')\n"
                )
                assertions.append(
                    "from dryv.compiler.execution.project import capture_author_entrypoint; "
                    f"assert capture_author_entrypoint({str(source)!r}).state.key == 'wheel-test'"
                )
            run(str(python), "-c", "; ".join(assertions), cwd=temporary)
            print(f"Verified wheel scenario: {name}", flush=True)

        for first, second in (("dryv-author", "dryv"), ("dryv", "dryv-author")):
            environment = temporary / ("order-" + first)
            run("uv", "venv", str(environment), cwd=temporary)
            python = environment / (
                "Scripts/python.exe" if os.name == "nt" else "bin/python"
            )
            for distribution in (first, second):
                run(
                    "uv",
                    "pip",
                    "install",
                    "--python",
                    str(python),
                    str(wheels[distribution]),
                    cwd=temporary,
                )
            run(str(python), "-c", "import dryv.author, dryv.engine", cwd=temporary)
            run("uv", "pip", "uninstall", "--python", str(python), first, cwd=temporary)
            remaining = "dryv.engine" if second == "dryv" else "dryv.author"
            run(str(python), "-c", f"import {remaining}", cwd=temporary)
            print(f"Verified install/uninstall order: {first}, {second}", flush=True)


if __name__ == "__main__":
    verify()
