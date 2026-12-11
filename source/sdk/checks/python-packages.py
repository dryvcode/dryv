#!/usr/bin/env python3
"""Verify independently installed wheels sharing the native dryv namespace."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, cast

ROOT = Path(__file__).resolve().parents[3]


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


class Position(TypedDict):
    line: int


class DiagnosticRange(TypedDict):
    start: Position


class Diagnostic(TypedDict):
    severity: str
    range: DiagnosticRange


class TypecheckResult(TypedDict):
    generalDiagnostics: list[Diagnostic]


def verify_installed_typing(python: Path, directory: Path) -> None:
    source = (
        "from dryv.author import dryv\n"
        "from dryv.author.schema import Field, Schema\n"
        "from dryv.author.http import Http, body\n"
        "domain = dryv.group('consumer')\n"
        "Title = domain.property('Title', dryv.Property.string())\n"
        "@domain.schema('Request')\n"
        "class Request(Schema):\n"
        "    title = Field(Title)\n"
        "Echo = domain.operation('Echo', dryv.Operation(input=Request, output=Request))\n"
        "Http.post('/echo').input(Echo.input, body())\n"
        "class Search(dryv.Parameters):\n"
        "    title = dryv.Parameter(Title)\n"
        "Rows = domain.read('Rows', dryv.Read(Request).params(Search).select(Request.title))\n"
        "@domain.schema('Row', query=Rows)\n"
        "class Row(Schema):\n"
        "    pass\n"
        "Listed = dryv.Operation(input=Request, output=Row, array=True)\n"
        "Listed.query(Rows, dryv.bind(Search.title, Listed.input.field(Request.title)))\n"
        "Price = domain.property('Price', dryv.Property.number.money(precision=18, scale=2))\n"
        "NullDefault = Field(Title).nullable().default(None)\n"
        "Selected = domain.projection('Selected', dryv.Projection(Request).purpose(dryv.ProjectionPurpose.CUSTOM).pick(Request.title))\n"
        "Forward = domain.operation('Forward', dryv.Operation(input=Selected, output=Selected))\n"
        "def forward(tx: dryv.Transaction[dryv.Schema]) -> dryv.Result[dryv.Schema]:\n"
        "    return dryv.result(Selected, tx.call('forward', Forward, tx.input))\n"
        "Signal = domain.operation('Signal', dryv.Operation())\n"
        "child = dryv.Workflow()\n"
        "nested = dryv.Nested(child).compensate(dryv.Call(Signal))\n"
        "class Named(dryv.Composite):\n"
        "    title = Field(Title)\n"
        "NamedValue = domain.property('Named', dryv.Property.composite(Named).description('Named value'))\n"
        "@domain.schema('Envelope')\n"
        "class Envelope(Schema):\n"
        "    named = Field(NamedValue)\n"
        "    names = Field(NamedValue).array(min=1)\n"
        "def nested_value(tx: dryv.Transaction[Envelope]) -> dryv.Value[str]:\n"
        "    return tx.input.field(Envelope.named).field(Named.title)\n"
        "def first_name(tx: dryv.Transaction[Envelope]) -> dryv.Value[str]:\n"
        "    return tx.input.field(Envelope.names).item(0).field(Named.title)\n"
        "@domain.schema('PartialEnvelope')\n"
        "class PartialEnvelope(Schema):\n"
        "    named = Field(NamedValue).nullable()\n"
        "class PartialContext(dryv.Context):\n"
        "    request = dryv.slot(PartialEnvelope)\n"
        "maybe = dryv.Environment(PartialContext).field(PartialContext.request).field(PartialEnvelope.named)\n"
        "def construct(tx: dryv.Transaction[Request]) -> dryv.Result[Request]:\n"
        "    dryv.bind(PartialEnvelope.named, tx.literal(None))\n"
        "    value = tx.object(Request, dryv.bind(Request.title, tx.literal('constant')))\n"
        "    return dryv.result(Request, value)\n"
        "child_app = domain.application('Child')\n"
        "child_app.groups(domain)\n"
        "Manage = domain.policy('Manage').role(dryv.PolicyRole.AUTHORIZATION).description('Allowed').tags('security')\n"
        "class IdentityContext(dryv.Context):\n"
        "    request = dryv.slot(Request)\n"
        "Identity = domain.computation('Identity', contexts=IdentityContext, output=Request, build=lambda context: context.field(IdentityContext.request))\n"
        "def evaluate_identity(tx: dryv.Transaction[Request]) -> dryv.Result[Request]:\n"
        "    value = tx.evaluate('identity', Identity, dryv.bind(IdentityContext.request, tx.input))\n"
        "    return dryv.result(Request, value)\n"
    )
    valid = directory / "valid_consumer.py"
    valid.write_text(source)
    invalid = directory / "invalid_consumer.py"
    errors = (
        "wrong_value = Field(Title).default(42)",
        "missing_field = Request.missing",
        "wrong_direction = Http.post('/bad').input(Echo.output, body())",
        "absent_port = dryv.Operation().input.field(Request.title)",
        "wrong_array = Http.get('/bad').input(Listed.output, body())",
        "invented_member = Row.title",
        "wrong_query_binding = dryv.bind(Search.title, Listed.output)",
        "dryv.Value('raw', 'scope')",
        "dryv.ObjectValue(Request, 'raw', 'scope')",
        "dryv.FieldBinding(Request.title, 'raw')",
        "dryv.ContextBinding('slot', 'raw')",
        "dryv.Result(Request, ())",
        "dryv.FlowValue('raw')",
        "nested.compensate(nested)",
        "maybe.field(Named.title)",
        "dryv.Expr('raw')",
        "dryv.ObjectExpr('raw', 'context')",
        "dryv.Construction(Request, 'raw', 'scope')",
        "dryv.bind(Request.title, dryv.Value[int]())",
        "dryv.ObjectComputation(Request, 'raw')",
        "dryv.ObjectComputed(Signal)",
        "maybe.item(0)",
        "dryv.QueryValue('raw', 'scope')",
        "dryv.Argument(Search.title, 'scope')",
        "dryv.Predicate('raw', 'scope')",
        "dryv.Order('raw', 'scope')",
        "Manage.role('authorization')",
    )
    invalid.write_text(source + "\n".join(errors) + "\n")
    expected = set(
        range(len(source.splitlines()) + 1, len(source.splitlines()) + len(errors) + 1)
    )
    mypy_config = directory / "mypy.ini"
    mypy_config.write_text("[mypy]\nstrict = true\n")
    compiler_project = ROOT / "source/plugins/authoring/python/compiler"
    mypy = (
        "uv",
        "run",
        "--project",
        str(compiler_project),
        "python",
        "-m",
        "mypy",
        "--config-file",
        str(mypy_config),
        "--python-executable",
        str(python),
    )
    run(*mypy, str(valid), cwd=directory)
    result = subprocess.run(
        (*mypy, str(invalid)),
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0, (
        "Installed mypy consumer unexpectedly accepted invalid source"
    )
    assert {
        int(line) for line in re.findall(r":(\d+): error:", result.stdout)
    } == expected, result.stdout
    pyright_config = directory / "pyrightconfig.json"
    pyright = (
        str(ROOT / "node_modules/.bin/pyright"),
        "--pythonpath",
        str(python),
        "--project",
        str(pyright_config),
    )
    pyright_config.write_text(
        json.dumps(
            {
                "typeCheckingMode": "strict",
                "include": [valid.name],
                "pythonVersion": "3.11",
            }
        )
    )
    run(*pyright, cwd=directory)
    pyright_config.write_text(
        json.dumps(
            {
                "typeCheckingMode": "strict",
                "include": [invalid.name],
                "pythonVersion": "3.11",
            }
        )
    )
    result = subprocess.run(
        (*pyright, "--outputjson"),
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0, (
        "Installed Pyright consumer unexpectedly accepted invalid source"
    )
    report = cast(TypecheckResult, json.loads(result.stdout))
    actual = {
        diagnostic["range"]["start"]["line"] + 1
        for diagnostic in report["generalDiagnostics"]
        if diagnostic["severity"] == "error"
    }
    assert actual == expected, result.stdout
    print("Verified installed consumer typing with mypy and Pyright", flush=True)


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
                    "from dryv.author import dryv\n"
                    "from dryv.author.policy.role import AUTHORIZATION\n"
                    "domain = dryv.Group('wheel')\n"
                    "Count = domain.property('Count', dryv.Property.integer())\n"
                    "class Quantity(dryv.Composite):\n"
                    "    quantity = dryv.Field(Count)\n"
                    "QuantityValue = domain.property('Quantity', dryv.Property.composite(Quantity))\n"
                    "class Check(dryv.Context):\n"
                    "    value = dryv.slot(QuantityValue)\n"
                    "Positive = domain.expression('Positive', contexts=Check, build=lambda context: dryv.expression.greater_than(context.field(Check.value).field(Quantity.quantity), dryv.expression.value(0)))\n"
                    "@domain.schema('Item')\n"
                    "class Item(dryv.Schema):\n"
                    "    quantity = dryv.Field(Count)\n"
                    "    @classmethod\n"
                    "    def invariants(cls) -> tuple[dryv.Invariant, ...]:\n"
                    "        return (dryv.Invariant('positive', Positive),)\n"
                    "Manage = domain.policy('Manage').role(AUTHORIZATION).tags('security')\n"
                    "child_app = domain.application('Child').groups(domain).policies(Manage)\n"
                    "app = dryv.App('wheel-test').groups(domain)\n"
                )
                assertions.append(
                    "from dryv.compiler.modules.execution.project import capture_author_entrypoint; "
                    f"captured = capture_author_entrypoint({str(source)!r}); "
                    "assert captured.state.key == 'wheel-test'; "
                    "from dryv.compiler.modules.lowering import compile_document; "
                    "assert compile_document(captured.state)['key'] == 'wheel-test'"
                )
                if "dryv" in distributions:
                    assertions.append(
                        "from dryv.compiler.modules.lowering import compile_ir; "
                        "from dryv.engine.modules.semantic.validation import validate_runtime_ir; "
                        "assert validate_runtime_ir(compile_ir(captured.state)).valid"
                    )
            run(str(python), "-c", "; ".join(assertions), cwd=temporary)
            if name == "author":
                verify_installed_typing(python, temporary)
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
