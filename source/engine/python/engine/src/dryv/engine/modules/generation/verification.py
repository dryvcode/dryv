"""Evaluate evidence from a trusted runner against an independently approved profile."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from graphlib import CycleError, TopologicalSorter

from dryv.engine.contracts.generation.delivery import ContractFact, DeliveryPlan, Responsibility
from dryv.engine.contracts.generation.verification import (
    Assessment,
    ReviewProfile,
    VerificationInputs,
    VerificationRun,
)

from .fingerprints import digest_value


def _files(items: list[ContractFact]) -> str:
    if len({fact.ref for fact in items}) != len(items) or any(not fact.digest for fact in items):
        raise ValueError("duplicate or incomplete verification inputs")
    return digest_value(sorted((fact.ref, fact.digest) for fact in items))


def verification_inputs(
    item: Responsibility,
    profile: ReviewProfile,
    binding: str,
    environment: str,
    implementation: list[ContractFact],
    verifier: list[ContractFact],
) -> VerificationInputs:
    """The client observes all source/helper inputs and independently controlled tests."""
    if {f.ref for f in implementation}.intersection(f.ref for f in verifier):
        raise ValueError("implementation and independent verifier files must be disjoint")
    if not implementation or not verifier or not environment or not binding:
        raise ValueError("verification requires implementation, verifier, environment and binding")
    return VerificationInputs(
        profile=digest_value(profile.model_dump(mode="json")),
        environment=environment,
        binding=digest_value([item.id, item.owner, binding]),
        contract=item.contract,
        implementation=_files(implementation),
        verifier=_files(verifier),
        facts=item.facts,
    )


def assess(
    item: Responsibility | None,
    profile: ReviewProfile,
    current: VerificationInputs | None,
    run: VerificationRun | None,
    *,
    retired: bool = False,
) -> Assessment:
    if item is None:
        if not retired:
            return Assessment(state="missing", reasons=["required responsibility is missing"])
        return Assessment(state="retired", reasons=["orphaned implementation"] if current else [])
    if current is None:
        return Assessment(state="missing", reasons=["bind an implementation"])
    if run and run.before != run.after:
        return Assessment(state="failed", reasons=["inputs changed during verification"])
    if run and current != run.before:
        changed = [
            key
            for key in type(current).model_fields
            if getattr(current, key) != getattr(run.before, key)
        ]
        old = {fact.ref: fact.digest for fact in run.before.facts}
        new = {fact.ref: fact.digest for fact in current.facts}
        return Assessment(
            state="stale",
            reasons=[
                *changed,
                *sorted(ref for ref in old.keys() | new.keys() if old.get(ref) != new.get(ref)),
            ],
        )
    if (
        profile.responsibility != item.id
        or profile.owner != item.owner
        or current.contract != item.contract
        or current.facts != item.facts
        or current.binding != digest_value([item.id, item.owner, profile.binding])
        or current.profile != digest_value(profile.model_dump(mode="json"))
        or current.environment != profile.environment
        or current.verifier != _files(profile.verifier)
    ):
        return Assessment(
            state="failed", reasons=["unapproved binding, contract, verifier or profile"]
        )
    if item.mode == "interface":
        return Assessment(state="partial", reasons=["interface has no executor"])
    expected = [case for cases in profile.expected.values() for case in cases]
    absent = [key for key in item.obligations if not profile.expected.get(key)]
    if absent or not expected:
        return Assessment(state="partial", reasons=[f"uncovered {key}" for key in absent])
    if any(len(cases) != len(set(cases)) for cases in profile.expected.values()) or any(
        not case for case in expected
    ):
        return Assessment(state="failed", reasons=["invalid reviewed scenario list"])
    if run is None:
        return Assessment(state="unverified", reasons=["execute approved scenarios"])
    counts = Counter(obs.scenario for obs in run.observations)
    if any(count != 1 for count in counts.values()) or counts.keys() - set(expected):
        return Assessment(state="failed", reasons=["duplicate or unexpected result"])
    failed = sorted(obs.scenario for obs in run.observations if not obs.passed)
    if failed:
        return Assessment(
            state="incompatible"
            if set(failed).intersection(profile.expected.get("compatibility", []))
            else "failed",
            reasons=failed,
        )
    missing = sorted(set(expected) - counts.keys())
    if missing:
        return Assessment(state="partial", reasons=missing)
    return Assessment(state="verified")


def assess_delivery(
    plan: DeliveryPlan,
    approved: Mapping[str, ReviewProfile],
    current: Mapping[str, VerificationInputs],
    runs: Mapping[str, VerificationRun],
) -> Assessment:
    """Gate a complete trusted production plan, including composed and client checks."""
    rows = {item.id: item for item in plan.responsibilities}
    required = set(plan.required)
    if (
        not required
        or len(rows) != len(plan.responsibilities)
        or len(required) != len(plan.required)
    ):
        return Assessment(state="failed", reasons=["empty or duplicate production inventory"])
    unmatched = sorted((approved.keys() | current.keys() | runs.keys()) - rows.keys())
    if unmatched:
        return Assessment(
            state="failed", reasons=[f"unexpected responsibility {key}" for key in unmatched]
        )
    missing: list[str] = []
    graph = TopologicalSorter(
        {key: tuple(dep for dep in item.dependencies if dep in rows) for key, item in rows.items()}
    )
    try:
        graph.prepare()
    except CycleError:
        return Assessment(state="failed", reasons=["circular delivery dependencies"])
    for role in ("transport", "service", "verification"):
        counts = Counter(
            f"{r.facet}:{r.operation}"
            for r in rows.values()
            if r.role == ("worker" if role == "transport" and r.facet == "WORKER" else role)
        )
        missing.extend(
            f"require one {role} for {key}"
            for key in sorted(required | counts.keys())
            if key not in required or counts[key] != 1
        )
    for key, item in sorted(rows.items()):
        scope = f"{item.facet}:{item.operation}"
        if scope not in required:
            missing.append(f"{key} has no selected operation")
        for dep in item.dependencies:
            if dep not in rows and not (dep.startswith("#/") and dep in item.obligations):
                missing.append(f"{key} requires {dep}")
        if key not in approved:
            missing.append(f"{key} needs an independent review profile")
            continue
        report = assess(item, approved[key], current.get(key), runs.get(key))
        if report.state != "verified":
            missing.append(f"{key} {report.state} ({', '.join(report.reasons)})")
    if missing:
        return Assessment(state="partial", reasons=missing)
    return Assessment(state="verified")
