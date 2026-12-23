"""Exercise the production activation contract before rendering or running adapters."""

import pytest

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualFile, VirtualWorkspace
from dryv.engine.modules.generation.planning import plan_project
from tests.support.paths import REPOSITORY_ROOT


@pytest.mark.parametrize(
    ("original", "replacement", "failure"),
    [
        ("", "", None),
        (
            '      - operation: { $ref: "#/operations/shelf.Check" }\n        role: provider',
            "",
            None,
        ),
        ('      - { $ref: "#/policies/shelf.Allowed" }', "", "operation.provider.missing"),
        ('      - { $ref: "#/policies/shelf.Issue" }', "", "operation.provider.missing"),
        ("policies/shelf.Issue", "policies/shelf.Allowed", "operation.provider.duplicate"),
        (
            "policy_providers:",
            'policy_providers:\n      - { $ref: "#/policies/shelf.Stale" }',
            "operation.provider.unused",
        ),
        ("expression policy", "", "planner.pack.security_unhandled"),
        ("duplicate activation", "", "operation.execution.duplicate"),
        ("repositories: true", "repositories: false", "operation.execution.disabled"),
        ("role: service", "role: query", "operation.implementation.unsupported"),
        ("shelf.Preview", "shelf.Check", "operation.implementation.duplicate"),
        ("role: provider", "role: service", "operation.implementation.unsupported"),
        ("role: query", "", "operation.implementation.missing"),
        ("driver: postgresql", "driver: sqlite", "pack.backend.mismatch"),
        (
            '      - operation: { $ref: "#/operations/shelf.Preview" }\n        role: service',
            "",
            "operation.execution.missing",
        ),
    ],
)
def test_mixed_execution_bindings(original: str, replacement: str, failure: str | None) -> None:
    fixture = REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed"
    packs = {
        "axum": "backend/axum-backend",
        "client": "clients/rust-client-sdk",
        "entities": "persistence/seaorm-entities",
    }
    usage = (fixture / "dryv.yaml").read_text()
    ir = (fixture / "dryv.ir.yaml").read_text()
    if original == "expression policy":
        ir = ir.replace("custom: true", 'rule: { $ref: "#/expressions/shelf.Denied" }').replace(
            "expressions:",
            """expressions:
  shelf.Denied:
    group: { $ref: "#/groups/shelf" }
    value: { operator: equal, left: { value: 1 }, right: { value: 2 } }""",
        )
        usage = usage.replace('      - { $ref: "#/policies/shelf.Allowed" }', "")
    elif original == "duplicate activation":
        block = usage.split("packs:\n  backend:\n", 1)[1].split("  client:\n", 1)[0]
        usage += "  second:\n" + block.replace("#/destinations/backend", "#/destinations/other")
        usage = usage.replace("destinations:\n", "destinations:\n  other: { path: second }\n")
    else:
        assert original in usage
        usage = usage.replace(original, replacement)
    files: list[VirtualFile] = [
        TextFile(path="dryv.ir.yaml", content=ir),
        TextFile(path="dryv.yaml", content=usage),
        *[
            TextFile(
                path=f"packs/{key}/" + path.relative_to(pack).as_posix(), content=path.read_text()
            )
            for key, folder in packs.items()
            for pack in [REPOSITORY_ROOT / "packs/unit" / folder]
            for path in sorted(pack.rglob("*"))
            if path.is_file()
        ],
    ]
    plan = plan_project(EngineProject(workspace=VirtualWorkspace(files=files)))
    if failure is None:
        assert plan.success, plan.diagnostics
    else:
        assert not plan.success
        assert failure in {issue.code for issue in plan.diagnostics}
