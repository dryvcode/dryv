"""Opt-in full delivery gate for the independent RPC delegate and generated clients."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from dryv.engine.contracts.generation.delivery import ContractFact, DeliveryPlan
from dryv.engine.contracts.generation.verification import (
    Observation,
    ReviewProfile,
    VerificationInputs,
    VerificationRun,
)
from dryv.engine.modules.generation.verification import assess_delivery, verification_inputs
from tests.support.paths import REPOSITORY_ROOT as ROOT

# Explicit reviewer inputs, outside the generated application. The oracle exercises
# direct and RPC first pages, hidden rows, restart, continuation and a stale page.
SCOPE = "main:#/applications/blog.Reader:RPC:#/operations/blog.Browse:"
OWNERS = {
    SCOPE + role: owner
    for role, owner in (
        ("client:client", "client"),
        ("service", "delegate"),
        ("transport", "server"),
        ("verification", "verifier"),
    )
}
APPROVAL = [
    ContractFact(
        ref="app/tests/database.rs",
        digest="9321f7a5109198712ed9ac514ec84926aea0d3da84417a4de44467d6c3b986f3",
    ),
    ContractFact(
        ref="app/Cargo.toml",
        digest="db4a10d5743c93e263a64bdffa5bf9d1f7d65f214023689ebca55cf6955a2aad",
    ),
]


def verify(work: Path) -> None:
    project = work / "reader"
    app = project / "app"
    shutil.copytree(ROOT / "source/sdk/tests/fixtures/projects/sqlite-pack", project)
    shutil.copytree(
        ROOT / "source/runtime/jsonrpc/rust",
        project / "runtime",
        ignore=shutil.ignore_patterns("target"),
    )
    for pack in (
        "types/rust",
        "clients/rust-jsonrpc-client",
        "backend/rust-jsonrpc-server",
        "persistence/rust-sqlite",
    ):
        shutil.copytree(ROOT / "packs/unit" / pack, project / "packs/unit" / pack)
    env = {
        **os.environ,
        "DRYV_STATE_HOME": str(work / "state"),
        "FIXTURE_DB": str(work / "reader.db"),
    }
    for command in ("trust", "generate"):
        subprocess.run(
            ["bun", ROOT / "source/cli/bin/dryv.ts", command, "--yes"],
            env=env,
            cwd=project,
            check=True,
        )
    plan = DeliveryPlan.model_validate_json((project / "checks/browse.json").read_bytes())
    assert {row.id: row.owner for row in plan.responsibilities} == OWNERS
    (app / "tests").mkdir()
    shutil.copyfile(app / "phases/v1.rs", app / "tests/database.rs")
    subprocess.run(["cargo", "generate-lockfile"], env=env, cwd=app, check=True)
    environment = "\n".join(
        subprocess.check_output([tool, "--version", "--verbose"], text=True)
        for tool in ("cargo", "rustc")
    )
    profiles = {
        key: ReviewProfile(
            name="RPC reader",
            responsibility=key,
            owner=owner,
            binding=f"fixture-sqlite-app/{owner}/browse",
            environment=environment,
            expected={
                "compatibility": ["compile"],
                # The same independently pinned case supplies the typed filter, size
                # and continuation, and checks both page IDs and the reply cursor.
                "input": ["round_trips_and_constraints"],
                "output": ["round_trips_and_constraints"],
                "behavior": ["round_trips_and_constraints"],
                "failure:#/failures/Stale": ["round_trips_and_constraints"],
            },
            verifier=APPROVAL,
        )
        for key, owner in OWNERS.items()
    }

    def observe() -> dict[str, VerificationInputs]:
        implementation: list[ContractFact] = []
        verifier: list[ContractFact] = []
        for path in sorted(project.rglob("*")):
            if not path.is_file():
                continue
            ref = path.relative_to(project).as_posix()
            target = (
                verifier
                if ref.startswith("app/tests/") or ref == "app/Cargo.toml"
                else implementation
            )
            target.append(
                ContractFact(ref=ref, digest=hashlib.sha256(path.read_bytes()).hexdigest())
            )
        assert verifier == sorted(APPROVAL, key=lambda f: f.ref), verifier
        return {
            row.id: verification_inputs(
                row,
                profiles[row.id],
                profiles[row.id].binding,
                environment,
                implementation,
                verifier,
            )
            for row in plan.responsibilities
        }

    before = observe()
    assert assess_delivery(plan, profiles, before, {}).state == "partial"
    result = subprocess.run(
        [
            "cargo",
            "test",
            "--locked",
            "--test",
            "database",
            "round_trips_and_constraints",
            "--",
            "--exact",
            "--nocapture",
        ],
        env={**env, "CARGO_TARGET_DIR": env.get("CARGO_TARGET_DIR", str(work / "build"))},
        cwd=app,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    print(result.stdout[-2000:])
    passed = (
        result.returncode == 0
        and result.stdout.count("test result: ok. 1 passed; 0 failed") == 1
        and result.stdout.count("typed stale failure and restart from page one passed.") == 1
    )
    after = observe()
    runs = {
        key: VerificationRun(
            before=before[key],
            after=after[key],
            observations=[
                Observation(
                    scenario="compile",
                    passed="Running tests/database.rs" in result.stdout
                    or "running 1 test" in result.stdout,
                ),
                Observation(scenario="round_trips_and_constraints", passed=passed),
            ],
        )
        for key in profiles
    }
    report = assess_delivery(plan, profiles, after, runs)
    for key, run in runs.items():
        print(key, run.model_dump_json())
    print(report.model_dump_json())
    assert report.state == "verified", report
    # Fresh project registration is independent of generated paths and oracle bytes.
    with (app / "src/lib.rs").open("a") as handle:
        handle.write("\n// changed implementation dependency\n")
    stale = assess_delivery(plan, profiles, observe(), runs)
    assert stale.state == "partial" and all("stale" in reason for reason in stale.reasons)
    print(stale.model_dump_json())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        verify(Path(folder))
