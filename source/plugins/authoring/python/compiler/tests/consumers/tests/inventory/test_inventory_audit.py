"""Semantic review may refine discovery buckets without dropping original obligations."""

from pathlib import Path

from capability_inventory import BaselineEntry, InventoryEntry, SemanticCapability, audit_catalog

ROOT = Path(__file__).resolve().parents[2]
NAME = "python:TransactionBuilder.evaluate"
CAPABILITY = "transactions.evaluation"
EVIDENCE = "tests/behavior/test_object_computations.py::test_computation_can_return_a_schema_without_an_extra_property"


def declarations() -> tuple[
    dict[str, InventoryEntry], dict[str, SemanticCapability], dict[str, BaselineEntry]
]:
    entries = {
        NAME: InventoryEntry(
            source="transactions.py",
            capability=CAPABILITY,
            domain="transactions",
            status="implemented",
            prototype="Transaction.evaluate",
            evidence=[EVIDENCE],
        )
    }
    catalog = {
        CAPABILITY: SemanticCapability(
            owner="Author; Compiler; Engine",
            canonical="TransactionStep(kind=evaluate).output",
            prototype=["Transaction.evaluate"],
            defaults="No effects, access or participation inferred",
            typing="Value types and context handles",
            checks="Output identity, reachability and symbolic scope",
            examples=["capability_examples/objectcomputation.py"],
            variants=[NAME],
            covered_variants=[NAME],
            evidence=[EVIDENCE],
            status="implemented",
            blocker=None,
        )
    }
    baseline = {
        NAME: BaselineEntry(source="transactions.py", capability="transactions.transaction-builder")
    }
    return entries, catalog, baseline


def test_semantic_regrouping_preserves_original_entrypoint_obligations() -> None:
    entries, catalog, baseline = declarations()
    assert audit_catalog(entries, catalog, baseline, ROOT) == []


def test_catalog_cannot_remove_original_entrypoints() -> None:
    entries, catalog, baseline = declarations()
    entries.clear()
    problems = audit_catalog(entries, catalog, baseline, ROOT)
    assert f"Missing baseline entrypoint: {NAME}" in problems


def test_catalog_rejects_duplicate_variants_and_missing_function_evidence() -> None:
    entries, catalog, baseline = declarations()
    capability = catalog[CAPABILITY]
    capability["variants"].append(NAME)
    capability["evidence"] = ["tests/behavior/test_object_computations.py::nonexistent_regression"]
    problems = audit_catalog(entries, catalog, baseline, ROOT)
    assert f"Missing or duplicate variants: {CAPABILITY}" in problems
    assert any("Missing regression evidence" in problem for problem in problems)


def test_catalog_rejects_incomplete_capabilities_marked_implemented() -> None:
    entries, catalog, baseline = declarations()
    entries[NAME]["status"] = "partial"
    problems = audit_catalog(entries, catalog, baseline, ROOT)
    assert f"Covered variants differ: {CAPABILITY}" in problems
    assert f"Incomplete capability marked implemented: {CAPABILITY}" in problems


def test_catalog_rejects_missing_examples_and_unmapped_entries() -> None:
    entries, catalog, baseline = declarations()
    catalog[CAPABILITY]["examples"] = ["nonexistent_example.py"]
    entries[NAME]["capability"] = "missing.capability"
    problems = audit_catalog(entries, catalog, baseline, ROOT)
    assert f"Unmapped entrypoint: {NAME}" in problems
    assert any("Missing example" in problem for problem in problems)


def test_catalog_rejects_nonexistent_entrypoint_evidence_even_when_family_evidence_exists() -> None:
    entries, catalog, baseline = declarations()
    entries[NAME]["evidence"] = [
        "tests/behavior/test_object_computations.py::nonexistent_regression"
    ]
    problems = audit_catalog(entries, catalog, baseline, ROOT)
    assert any("Missing entrypoint regression evidence" in problem for problem in problems)
