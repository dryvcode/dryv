"""A reviewer owns expected outcomes, separately from the adapter and its helpers."""

import hashlib
import subprocess
import sys
from pathlib import Path

from dryv.engine.contracts.generation.delivery import ContractFact, Responsibility
from dryv.engine.contracts.generation.verification import (
    Observation,
    ReviewProfile,
    VerificationInputs,
    VerificationRun,
)
from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.generation.fingerprints import contract_facts, digest_value
from dryv.engine.modules.generation.verification import assess, verification_inputs
from dryv.engine.modules.semantic.loading import load
from tests.support.paths import REPOSITORY_ROOT


def test_dependencies_follow_meaning_and_separate_clients() -> None:
    ir = load(REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed/dryv.ir.yaml")
    assert isinstance(ir, DryvIR)

    def capture(client: bool = False) -> list[ContractFact]:
        return contract_facts(ir, "#/operations/shelf.Lookup", client=client)

    original = capture()
    ir.schemas.pop("shelf.Custodian")
    assert capture() == original
    query = ir.queries["shelf.Labels"]
    ir.queries["shelf.Labels"] = query.model_copy(update={"most": 7})
    assert capture() != original
    server, client = capture(), capture(True)
    schema = ir.schemas["shelf.Book"]
    assert schema.facets and schema.facets.storage
    other = ir.schemas["shelf.Offer"]
    assert other.facets and other.facets.storage
    ir.schemas["shelf.Book"] = schema.model_copy(
        update={
            "facets": schema.facets.model_copy(
                update={
                    "storage": schema.facets.storage.model_copy(
                        update={"indexes": other.facets.storage.indexes}
                    )
                }
            )
        }
    )
    assert capture() != server and capture(True) == client


def test_adapter_update_cycle(tmp_path: Path) -> None:
    source = tmp_path / "adapter.py"
    helper = tmp_path / "helper.py"
    fixture = tmp_path / "expected.txt"
    verifier = tmp_path / "verify.py"
    source.write_text("from helper import cap\ndef page(): return cap\n")
    helper.write_text("cap=50\n")
    verifier.write_text(
        "from adapter import page\nfrom pathlib import Path\nassert page()==int(Path('expected.txt').read_text())\n"
    )
    fixture.write_text("50")

    def files(*paths: Path) -> list[ContractFact]:
        return [
            ContractFact(ref=path.name, digest=hashlib.sha256(path.read_bytes()).hexdigest())
            for path in paths
        ]

    def contract(signature: str, limit: int) -> Responsibility:
        facts = [
            ContractFact(ref="signature", digest=digest_value(signature)),
            ContractFact(ref="limit", digest=digest_value(limit)),
        ]
        return Responsibility(
            id="list:service",
            operation="list",
            role="service",
            facet="http",
            mode="service",
            owner="local",
            dependencies=[],
            guarantees=[],
            symbols=["page"],
            obligations=["compatibility", "behavior"],
            facts=facts,
            contract=digest_value([signature, limit]),
        )

    def review() -> ReviewProfile:
        return ReviewProfile(
            name="page",
            responsibility="list:service",
            owner="local",
            binding="adapter.page",
            environment=sys.version,
            expected={"compatibility": ["call"], "behavior": ["default"]},
            verifier=files(verifier, fixture),
        )

    def snapshot() -> VerificationInputs:
        return verification_inputs(
            item,
            profile,
            "adapter.page",
            sys.version,
            files(source, helper),
            files(verifier, fixture),
        )

    def execute() -> VerificationRun:
        before = snapshot()
        results = []
        for scenario, cmd in [
            ("call", ["-c", "from adapter import page; page(" + arguments + ")"]),
            ("default", [verifier.name]),
        ]:
            check = subprocess.run(
                [sys.executable, "-B", *cmd], cwd=tmp_path, capture_output=True, check=False
            )
            if check.returncode:
                assert (
                    b"TypeError" if scenario == "call" else b"AssertionError"
                ) in check.stderr or b"TypeError" in check.stderr
            results.append(Observation(scenario=scenario, passed=check.returncode == 0))
        return VerificationRun(before=before, after=snapshot(), observations=results)

    arguments = ""
    item = contract("()", 50)
    profile = review()
    assert assess(item, profile, None, None).state == "missing"
    assert assess(item, profile, snapshot(), None).state == "unverified"
    run = execute()
    assert assess(item, profile, snapshot(), run).state == "verified"
    assert (
        assess(
            item.model_copy(update={"obligations": [*item.obligations, "failure:missing"]}),
            profile,
            snapshot(),
            run,
        ).state
        == "partial"
    )
    original = files(source, verifier)
    arguments = "None"
    item = contract("(limit)", 50)
    assert assess(item, profile, snapshot(), run).state == "stale"
    assert assess(item, profile, snapshot(), execute()).state == "incompatible"
    assert files(source, verifier) == original
    source.write_text("from helper import cap\ndef page(limit=None): return limit or cap\n")
    run = execute()
    assert assess(item, profile, snapshot(), run).state == "verified"
    item = contract("(limit)", 37)
    fixture.write_text("37")
    assert assess(item, profile, snapshot(), run).state == "stale"
    profile = review()
    assert assess(item, profile, snapshot(), execute()).state == "failed"
    untouched = files(source)
    old = execute()
    helper.write_text("cap=37\n")
    assert assess(item, profile, snapshot(), old).reasons == ["implementation"]
    run = execute()
    assert assess(item, profile, snapshot(), run).state == "verified"
    assert files(source) == untouched
    assert (
        assess(
            item, profile, snapshot(), run.model_copy(update={"observations": run.observations[:1]})
        ).state
        == "partial"
    )
    assert (
        assess(
            item, profile, snapshot(), run.model_copy(update={"observations": run.observations * 2})
        ).state
        == "failed"
    )
    assert assess(None, profile, snapshot(), run, retired=True).reasons == [
        "orphaned implementation"
    ]
    verifier.write_text("pass\n")
    assert assess(item, profile, snapshot(), run).state == "stale"
    assert assess(item, profile, snapshot(), execute()).state == "failed"
    assert (
        assess(item, profile, snapshot(), run.model_copy(update={"after": snapshot()})).state
        == "failed"
    )


def test_contract_changes_reach_composed_responsibilities(tmp_path: Path) -> None:
    original = (
        REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed/dryv.ir.yaml"
    ).read_text()
    path = tmp_path / "test.ir.yaml"

    def facts(text: str) -> dict[str, str]:
        path.write_text(text)
        ir = load(path)
        assert isinstance(ir, DryvIR)
        return {
            item.ref: item.digest
            for item in contract_facts(ir, "#/operations/shelf.IssueDelivery", client=False)
        }

    initial = facts(original)
    assert facts(original + "\n# Formatting has no effect\n") == initial
    for before, after, ref in [
        ("range: { min: 0 }", "range: { min: 1 }", "properties/primitives/shelf.Count"),
        (
            "custom: true",
            'custom: true\n    includes: [{ $ref: "#/policies/shelf.Issue" }]',
            "policies/shelf.Allowed",
        ),
        (
            "kind: transaction",
            "kind: transaction\n    isolation: serializable",
            "queries/shelf.Issuance",
        ),
        ("code: REFUSED", "code: DECLINED", "failures/shelf.Refused"),
        ("value: pending", "value: staged", "queries/shelf.Issuance"),
    ]:
        changed = facts(original.replace(before, after, 1))
        assert changed["#/" + ref] != initial["#/" + ref]


def test_transaction_transfer_refuses_invalid_sources(tmp_path: Path) -> None:
    import pytest

    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.semantic.transactions import validate_transaction_operation

    original = (
        REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed/dryv.ir.yaml"
    ).read_text()
    path = tmp_path / "test.ir.yaml"
    for replacement, reason in [
        ("step: computed, path: [secret]", "sensitive"),
        ("step: missing, path: [code]", "earlier available"),
        ("step: computed, path: [expires]", "binding types"),
    ]:
        path.write_text(original.replace("step: stored, path: [code]", replacement))
        ir = load(path)
        assert isinstance(ir, DryvIR)
        query = ir.queries["shelf.Issuance"]
        assert isinstance(query, TransactionQuery)
        op = ir.operations["shelf.IssueDelivery"]
        with pytest.raises(ValueError, match=reason):
            validate_transaction_operation(ir, "shelf.IssueDelivery", op, query)
        with pytest.raises(ValueError, match="participant failures"):
            validate_transaction_operation(
                ir, "shelf.IssueDelivery", op.model_copy(update={"failures": []}), query
            )


def test_delivery_requires_composed_evidence_and_exact_review_set() -> None:
    from dryv.engine.contracts.generation.delivery import DeliveryPlan
    from dryv.engine.modules.generation.verification import assess_delivery

    service = Responsibility(
        id="read:service",
        operation="read",
        facet="HTTP",
        role="service",
        owner="store",
        mode="generated",
        dependencies=[],
        guarantees=[],
        symbols=["read"],
        obligations=["compatibility", "behavior"],
        facts=[],
        contract="read-v1",
    )
    rows = [
        service,
        service.model_copy(
            update={"id": "http", "role": "transport", "dependencies": [service.id]}
        ),
        service.model_copy(
            update={"id": "composition", "role": "verification", "dependencies": ["http"]}
        ),
    ]
    plan = DeliveryPlan(
        source="main",
        application="Reader",
        required=["HTTP:read"],
        excluded=[],
        responsibilities=rows,
    )
    oracle = [ContractFact(ref="oracle", digest="approved")]
    profiles = {
        row.id: ReviewProfile(
            name="read",
            responsibility=row.id,
            owner=row.owner,
            binding=row.id,
            environment="test",
            expected={"compatibility": ["bind"], "behavior": ["observe"]},
            verifier=oracle,
        )
        for row in rows
    }
    inputs = {
        row.id: verification_inputs(
            row,
            profiles[row.id],
            row.id,
            "test",
            [ContractFact(ref="package", digest="impl")],
            oracle,
        )
        for row in rows
    }
    runs = {
        key: VerificationRun(
            before=snapshot,
            after=snapshot,
            observations=[
                Observation(scenario="bind", passed=True),
                Observation(scenario="observe", passed=True),
            ],
        )
        for key, snapshot in inputs.items()
    }
    assert assess_delivery(plan, profiles, inputs, runs).state == "verified"
    composed = runs.pop("composition")
    assert assess_delivery(plan, profiles, inputs, runs).state == "partial"
    runs["composition"] = composed.model_copy(
        update={"observations": [Observation(scenario="observe", passed=False)]}
    )
    assert assess_delivery(plan, profiles, inputs, runs).reasons == ["composition failed (observe)"]
    del runs["composition"], profiles["composition"], inputs["composition"]
    truncated = plan.model_copy(update={"responsibilities": rows[:2]})
    assert assess_delivery(truncated, profiles, inputs, runs).state == "partial"
    assert assess_delivery(plan, profiles, inputs, runs).state == "partial"
    runs["other"] = composed
    assert assess_delivery(plan, profiles, inputs, runs).state == "failed"


def test_nested_provider_path_inherits_sensitive_container(tmp_path: Path) -> None:
    import pytest

    from dryv.engine.contracts.semantic.definitions.transactions import TransactionQuery
    from dryv.engine.modules.semantic.transactions import validate_transaction_operation

    fixture = REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed/dryv.ir.yaml"
    path = tmp_path / "nested.ir.yaml"
    path.write_text(
        fixture.read_text()
        .replace(
            '  shelf.Prepared:\n    tags: [private]\n    group: { $ref: "#/groups/shelf" }\n    fields:',
            """  shelf.Prepared:
    tags: [private]
    group: { $ref: "#/groups/shelf" }
    fields:
      identity: { kind: schema, $ref: "#/schemas/shelf.Label", sensitive: true }""",
        )
        .replace("step: stored, path: [code]", "step: computed, path: [identity, code]")
    )
    ir = load(path)
    assert isinstance(ir, DryvIR)
    query = ir.queries["shelf.Issuance"]
    assert isinstance(query, TransactionQuery)
    with pytest.raises(ValueError, match="sensitive"):
        validate_transaction_operation(
            ir, "shelf.IssueDelivery", ir.operations["shelf.IssueDelivery"], query
        )


def test_scope_relocation_preserves_operation_and_separates_layout_determinant() -> None:
    ir = load(REPOSITORY_ROOT / "source/sdk/tests/fixtures/projects/axum-mixed/dryv.ir.yaml")
    assert isinstance(ir, DryvIR)

    def facts() -> dict[str, str]:
        return {
            item.ref: item.digest
            for item in contract_facts(ir, "#/operations/shelf.Lookup", client=False)
        }

    before = facts()
    feature = ir.features["shelf.Library"]
    ir.features["shelf.Library"] = feature.model_copy(update={"module_scope": "Archive"})
    after = facts()
    assert before.keys() == after.keys()
    assert {key for key in before if before[key] != after[key]} == {"#/features/shelf.Library"}
