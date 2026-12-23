"""Opt-in installed-client proof. Run as a module in the Engine test environment."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from dryv.engine.contracts.generation.delivery import ContractFact, DeliveryPlan, Responsibility
from dryv.engine.contracts.generation.verification import (
    Observation,
    ReviewProfile,
    VerificationInputs,
    VerificationRun,
)
from dryv.engine.modules.generation.verification import assess, verification_inputs
from tests.support.paths import REPOSITORY_ROOT as ROOT


def verify(work: Path) -> None:
    project = work / "consumer"
    checks = project / "checks"
    adapter = checks / "adapter_lookup.rs"
    interface = checks / "lookup.rs"
    tests = checks / "oracle.rs"
    ir = project / "dryv.ir.yaml"
    shutil.copytree(ROOT / "source/sdk/tests/fixtures/projects/axum-mixed", project)
    for name, pack in (
        ("axum", "backend/axum-backend"),
        ("client", "clients/rust-client-sdk"),
        ("entities", "persistence/seaorm-entities"),
    ):
        shutil.copytree(ROOT / "packs/unit" / pack, project / "packs" / name)
    env = {**os.environ, "DRYV_STATE_HOME": str(work / "state")}
    cli = ["bun", str(ROOT / "source/cli/bin/dryv.ts")]

    def command(*args: str) -> str:
        result = subprocess.run(
            [*cli, *args], cwd=project, env=env, capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    def generate(*args: str) -> Responsibility:
        command("generate", "--yes", *args)
        plan = DeliveryPlan.model_validate_json((checks / "delivery.json").read_bytes())
        return next(
            row
            for row in plan.responsibilities
            if row.role == "repository" and row.operation.endswith(".Lookup")
        )

    def files(*paths: Path) -> list[ContractFact]:
        return [
            ContractFact(
                ref=str(p.relative_to(project)), digest=hashlib.sha256(p.read_bytes()).hexdigest()
            )
            for p in sorted(paths)
        ]

    # Independent approvals for the four reviewed generated harnesses. Never
    # approve the bytes under test merely because they were regenerated.
    approved = {
        ("ShelfLabel", 10): "13f5f0939ff2ace31464309361d6a6b97f4819794e6e8114142c23a57f24f5f4",
        ("ShelfChoice", 10): "3256423e7971b6750c6acdb391af7e2081b005e8361fdbc212ba0dbe611a520a",
        ("ShelfChoice", 1): "dd9e45839a10c404489532cffceece0fc372192530b0ae2f28063963ec00b1e7",
        ("ShelfChoice", 3): "c214acf6a2997f3b5afeecf413fcc686dbba5b08000103f1ae38a2a3d6d9fcfc",
    }

    def review(name: str, limit: int) -> ReviewProfile:
        return ReviewProfile(
            name="bounded rows",
            responsibility=item.id,
            owner=item.owner,
            binding="adapter_lookup::execute",
            environment=rust,
            expected={"compatibility": ["bind"], "behavior": ["result"], "read-bound": ["result"]},
            verifier=[
                ContractFact(ref="checks/lookup.rs", digest=approved[name, limit]),
                ContractFact(
                    ref="checks/oracle.rs",
                    digest="f77ff88394eaace22cd242f10851686387a5cc1d677ba427741f031ad93ef3d8",
                ),
                ContractFact(
                    ref="checks/Cargo.toml",
                    digest="f0d79db69c084a7a127680e7250dfb2a5eb1468ced33d0d8384c050a1b966ddd",
                ),
            ],
        )

    def inputs() -> VerificationInputs:
        return verification_inputs(
            item,
            profile,
            profile.binding,
            rust,
            files(adapter, checks / "Cargo.lock", *(project / "generated/src").rglob("*.rs")),
            files(interface, tests, checks / "Cargo.toml"),
        )

    def run(state: str, diagnostic: str = "") -> VerificationRun:
        before = inputs()
        result = subprocess.run(
            ["cargo", "run", "--locked", "--quiet"],
            cwd=checks,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            assert diagnostic and diagnostic in result.stderr, result.stderr[-1800:]
        bound = "error[E" not in result.stderr
        observations = [Observation(scenario="bind", passed=bound)]
        if bound:
            observations.append(Observation(scenario="result", passed=result.returncode == 0))
        record = VerificationRun(before=before, after=inputs(), observations=observations)
        report = assess(item, profile, inputs(), record)
        print(report.model_dump_json(), diagnostic, inputs().model_dump_json(), flush=True)
        assert report.state == state, report
        return record

    rust = subprocess.check_output(["rustc", "--version"], text=True).strip()
    command("trust", "--yes")
    original = ir.read_text()
    item = generate()
    assert not adapter.exists()
    proposal = work / "state" / "projects"

    def proposed() -> str:
        return next(
            p.read_text()
            for p in proposal.rglob("proposals/*.json")
            if "adapter_lookup.rs" in p.read_text()
        )

    first = proposed()
    assert item.id in first
    generate("--starter", "checks/adapter_lookup.rs")
    subprocess.run(["cargo", "generate-lockfile"], env=env, cwd=checks, check=True)
    profile = review("ShelfLabel", 10)
    run("failed", "Missing implementation")
    adapter.write_bytes((checks / "accepted.rs").read_bytes())
    previous = run("verified")
    preserved = files(adapter, tests)
    generate("--starter", "checks/adapter_lookup.rs")
    assert files(adapter, tests) == preserved
    before, after = original.split("  shelf.Lookup:\n")
    updated = (
        before.replace(
            "  shelf.Label:\n",
            '  shelf.Choice:\n    group: { $ref: "#/groups/shelf" }\n    fields:\n      code: { kind: property, $ref: "#/properties/primitives/shelf.Code" }\n  shelf.Label:\n',
        )
        + "  shelf.Lookup:\n"
        + after.replace("#/schemas/shelf.Label", "#/schemas/shelf.Choice", 1)
    )
    ir.write_text(updated)
    item = generate()
    assert files(adapter, tests) == preserved and proposed() != first
    assert '"before": "use shelf_api' in proposed() and '"after": "use shelf_api' in proposed()
    print(first, proposed(), preserved)
    profile = review("ShelfChoice", 10)
    report = assess(item, profile, inputs(), previous)
    assert report.state == "stale"
    print(report)
    run("incompatible", "error[E0308]")
    adapter.write_text(adapter.read_text().replace("ShelfLabel", "ShelfChoice"))
    previous = run("verified")
    for limit in (1, 3):
        ir.write_text(
            updated.replace("shelf.Labels:\n    most: 10", f"shelf.Labels:\n    most: {limit}")
        )
        current = files(adapter, tests)
        item = generate()
        assert '"proposal": null' in proposed() and "#/queries/shelf.Labels" in proposed()
        print(proposed())
        profile = review("ShelfChoice", limit)
        report = assess(item, profile, inputs(), previous)
        print(report)
        assert report.state == "stale"
        assert current == files(adapter, tests)
        if limit == 1:
            run("failed", "Declared read bound exceeded")
        else:
            run("verified")
    adapter.unlink()
    generate()
    assert not adapter.exists()
    print(
        "Explicit scaffold, signature, semantic change and unchanged implementation recovery passed."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(folder))
