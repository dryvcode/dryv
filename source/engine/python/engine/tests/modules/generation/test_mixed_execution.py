"""Exercise the production activation contract before rendering or running adapters."""

import pytest

from dryv.engine.contracts.engine import EngineProject, TextFile, VirtualFile, VirtualWorkspace
from dryv.engine.modules.generation.planning import plan_project
from tests.support.paths import REPOSITORY_ROOT


@pytest.mark.parametrize(
    ("original", "replacement", "failure"),
    [
        ("", "", None),
        ("role: rank", "role: query", "operation.implementation.projection"),
        ("role: query", "role: rank", "operation.implementation.ranking"),
        (
            'service: { $ref: "#/packs/services" }',
            'service: { $ref: "#/packs/repository" }',
            "delivery.worker.invalid",
        ),
        (
            "    workers:",
            '    workers:\n      - operation: { $ref: "#/operations/shelf.Stats" }\n        service: { $ref: "#/packs/services" }',
            "delivery.worker.duplicate",
        ),
        (
            '    verifier: { $ref: "#/packs/verification" }',
            '    verifier: { $ref: "#/packs/backend" }',
            "delivery.verifier.missing",
        ),
        ('    verifier: { $ref: "#/packs/verification" }', "", "delivery.verifier.missing"),
        (
            "      repositories: true",
            "      repositories: true\n    exclude: { tags: report }",
            "delivery.owner.missing",
        ),
        (
            "    production: true\n    policy_providers:",
            "    production: false\n    policy_providers:",
            "delivery.owner.missing",
        ),
        (
            '      - operation: { $ref: "#/operations/shelf.IssueDelivery" }\n        role: provider',
            "",
            "operation.participant.missing",
        ),
        (
            "paging",
            "keyset: { limit: size, after: cursor, max_limit: 10 }",
            "operation.implementation.paging",
        ),
        (
            "paging",
            "page: { limit: size, offset: offset, max_limit: 10 }",
            "operation.implementation.paging",
        ),
        (
            "paging",
            "pages: { page: number, size: size, max_size: 10 }",
            "operation.implementation.paging",
        ),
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
        ("unbounded", "", "operation.implementation.projection"),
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
    if original == "unbounded":
        ir = ir.replace("shelf.Labels:\n    most: 10", "shelf.Labels:")
    elif original == "paging":
        # The adapter is attached to a schema input, with no operation-level paging.
        ir = ir.replace("shelf.Labels:\n    most: 10", f"shelf.Labels:\n    {replacement}")
        key = (
            "cursor"
            if "keyset:" in replacement
            else "number"
            if "pages:" in replacement
            else "offset"
        )
        limit = '{ $ref: "#/properties/primitives/shelf.Count" }'
        value = '{ $ref: "#/properties/primitives/shelf.Code" }' if key == "cursor" else limit
        optional = ", optional: true" if key == "cursor" else ""
        begin, end = ir.split("  shelf.Labels:\n")
        end = end.replace(
            "    parameters:\n",
            f"""    order:
      - direction: asc
        column:
          field: {{ $ref: "#/schemas/shelf.Book", field: code }}
    parameters:
      size: {{ value: {limit} }}
      {key}: {{ value: {value}{optional} }}
""",
            1,
        )
        begin = begin.replace(
            "  shelf.Label:\n",
            f"""  shelf.Request:
    group: {{ $ref: "#/groups/shelf" }}
    fields:
      code: {{ kind: property, $ref: "#/properties/primitives/shelf.Code" }}
      size: {{ kind: property, $ref: "#/properties/primitives/shelf.Count" }}
      {key}: {{ kind: property, $ref: "#/properties/primitives/shelf.{"Code" if key == "cursor" else "Count"}"{optional} }}
  shelf.Label:
""",
        )
        reads, lookup = end.split("  shelf.Lookup:\n")
        lookup = lookup.replace("#/schemas/shelf.Label", "#/schemas/shelf.Request", 1)
        lookup = lookup.replace(
            "      parameters:\n",
            "      parameters:\n"
            + "".join(
                f"""        {name}:
          kind: input
          port: {{ $ref: "#/operations/shelf.Lookup", direction: input, field: {name} }}
"""
                for name in ("size", key)
            ),
            1,
        )
        ir = begin + "  shelf.Labels:\n" + reads + "  shelf.Lookup:\n" + lookup
    elif original == "expression policy":
        ir = ir.replace("custom: true", 'rule: { $ref: "#/expressions/shelf.Denied" }').replace(
            "expressions:",
            """expressions:
  shelf.Denied:
    group: { $ref: "#/groups/shelf" }
    value: { operator: equal, left: { value: 1 }, right: { value: 2 } }""",
        )
        usage = usage.replace('      - { $ref: "#/policies/shelf.Allowed" }', "")
    elif original == "duplicate activation":
        usage = usage.replace(
            '      - { $ref: "#/packs/backend" }',
            '      - { $ref: "#/packs/backend" }\n      - { $ref: "#/packs/second" }',
        )
        block = usage.split("packs:\n  backend:\n", 1)[1].split("  client:\n", 1)[0]
        usage += "  second:\n" + block.replace("#/destinations/backend", "#/destinations/other")
        usage = usage.replace("destinations:\n", "destinations:\n  other: { path: second }\n")
    else:
        assert original in usage
        usage = usage.replace(original, replacement)
    files: list[VirtualFile] = [
        *[
            TextFile(path=local.relative_to(fixture).as_posix(), content=local.read_text())
            for local in sorted((fixture / "dryv/packs").rglob("*"))
            if local.is_file()
        ],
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
        (delivery,) = plan.deliveries
        ranked = [row for row in delivery.responsibilities if row.operation.endswith(".Ranked")]
        assert any(row.role == "repository" and row.mode == "generated" for row in ranked)
        assert any(row.mode == "rank" and "visibility" in row.obligations for row in ranked)
        assert "HTTP:#/operations/shelf.Stats" in delivery.required
        assert "WORKER:#/operations/shelf.Stats" in delivery.required
        assert "WORKER:#/operations/shelf.Tickets" in delivery.required
        worker = {
            item.role: item
            for item in delivery.responsibilities
            if item.facet == "WORKER" and item.operation.endswith(".Stats")
        }
        assert worker["service"].owner == "services"
        assert worker["repository"].owner == "repository"
        assert (
            worker["repository"].dependencies[0].endswith("HTTP:#/operations/shelf.Stats:service")
        )
        assert worker["service"].dependencies == [worker["repository"].id]
        roles = {
            item.role: item
            for item in delivery.responsibilities
            if item.operation.endswith(".IssueDelivery")
        }
        assert roles["provider"].mode == "provider"
        assert roles["verification"].owner == "verification"
        assert "failure:#/failures/shelf.Refused" in roles["provider"].obligations
        assert "#/operations/shelf.Prepare" in {item.ref for item in roles["provider"].facts}
        assert "#/schemas/shelf.Delivery" in {item.ref for item in roles["repository"].facts}
        assert roles["client"].owner == "client"
    else:
        assert not plan.success
        assert failure in {issue.code for issue in plan.diagnostics}


@pytest.mark.parametrize(
    ("before", "after", "code"),
    [
        ("", "", None),
        (
            '      operation.implementation: { $ref: "#/packs/storage" }',
            "",
            "operation.executor.missing",
        ),
        ("executor_crate: fixture_storage", "executor_crate: other", "operation.executor.invalid"),
        ("rpc_services: true", "rpc_services: false", "operation.execution.disabled"),
        ("    most: 2", "", "operation.executor.unsupported"),
        ("delivery: at-most-once", "delivery: at-least-once", "operation.executor.unsupported"),
        ("precision: millisecond", "precision: microsecond", "operation.executor.unsupported"),
        (
            "  notes.List:\n",
            "  notes.List:\n    access: { authenticated: true }\n",
            "operation.executor.unsupported",
        ),
    ],
)
def test_rpc_executor_contract_before_render(before: str, after: str, code: str | None) -> None:
    fixture = REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/sqlite-execution"
    files: list[VirtualFile] = []
    for name in ("dryv.yaml", "dryv.ir.yaml"):
        source = (fixture / name).read_text()
        files.append(TextFile(path=name, content=source.replace(before, after)))
    for unit in (
        "persistence/rust-sqlite",
        "types/rust",
        "backend/rust-jsonrpc-server",
        "clients/rust-jsonrpc-client",
    ):
        for file in sorted((REPOSITORY_ROOT / "packs/unit" / unit).rglob("*")):
            if file.is_file():
                files.append(
                    TextFile(
                        path=file.relative_to(REPOSITORY_ROOT).as_posix(), content=file.read_text()
                    )
                )
    plan = plan_project(EngineProject(workspace=VirtualWorkspace(files=files)))
    if code:
        assert not plan.success and not plan.artifacts
        assert any(item.code == code for item in plan.diagnostics), plan.diagnostics
    else:
        assert plan.success, plan.diagnostics
        (delivery,) = plan.deliveries
        assert len(delivery.required) == 11
        for required in delivery.required:
            owners = {
                row.role: row.owner
                for row in delivery.responsibilities
                if row.operation == required.split(":", 1)[1]
            }
            if required.endswith("notes.Visible"):
                assert owners.pop("policy") == "server"
            assert owners == {
                "repository": "storage",
                "transport": "server",
                "service": "storage",
                "client": "client",
            }
