from __future__ import annotations

from collections.abc import Mapping
from typing import cast

from dryv.engine.contracts.generation.packs import SLOT_SUBJECTS, SlotName
from dryv.engine.contracts.semantic import Operation
from dryv.engine.modules.generation.planning.models import (
    BoundProvider,
    FileIdentity,
    GeneratedDependency,
    PlannedFileArtifact,
    PlannedRepresentation,
    PlanningError,
    RepresentationIndex,
    RepresentationKey,
    SubjectIdentity,
    TemplateInvocationPlan,
)
from dryv.engine.modules.generation.planning.resolution.references import semantic_references
from dryv.engine.modules.generation.planning.selection import (
    SemanticIndexes,
    subject_identity_from_ref,
)
from dryv.engine.modules.semantic.transactions import transaction_participants


def _reachable(
    start: SubjectIdentity,
    indexes: SemanticIndexes,
    cache: dict[SubjectIdentity, frozenset[SubjectIdentity]],
) -> frozenset[SubjectIdentity]:
    """Every subject a subject's references reach, following schemas and projection sources."""
    if start in cache:
        return cache[start]
    seen: set[SubjectIdentity] = set()
    pending = [start]
    while pending:
        current = pending.pop()
        try:
            indexed = indexes.selection.resolve(current)
        except PlanningError:  # an identity the selection index cannot resolve has no references
            continue
        nexts = set(semantic_references(indexed, indexes.ir, queries=True))
        if isinstance(indexed.item, Operation):
            # Participant interfaces need their own value types, even when the
            # participant is intentionally absent from the transport selection.
            for ref in transaction_participants(indexes.ir, indexed.item):
                op = indexes.ir.operations[ref.removeprefix("#/operations/")]
                for _, value in op.value_refs():
                    if (identity := subject_identity_from_ref(value.ref)) is not None:
                        nexts.add(identity)
        projection = getattr(getattr(indexed, "item", None), "projection", None)
        if projection is not None:
            source = subject_identity_from_ref(projection.source.ref)
            if source is not None:
                nexts.add(source)
        for item in nexts:
            if item not in seen and item != start:
                seen.add(item)
                pending.append(item)
    cache[start] = frozenset(seen)
    return cache[start]


def _global_producer(
    invocations: tuple[TemplateInvocationPlan, ...],
    artifacts: tuple[PlannedFileArtifact, ...],
    pack: object,
    template: str,
    consumer: SubjectIdentity,
) -> PlannedRepresentation | None:
    """A global template (one file, no subject) as a producer for a consumer's member import."""
    for candidate in invocations:
        if (
            candidate.pack != pack
            or candidate.template_key != template
            or candidate.kind != "global"
        ):
            continue
        files = tuple(
            item.identity
            for item in artifacts
            if item.invocation is not None and item.invocation == candidate.identity
        )
        if len(files) != 1:
            return None
        return PlannedRepresentation(
            key=RepresentationKey(pack=candidate.pack, template=template, subject=consumer),
            invocation=candidate.identity,
            files=files,
            symbols=candidate.output.symbols,
        )
    return None


def resolve_generated_dependencies(
    *,
    invocations: tuple[TemplateInvocationPlan, ...],
    artifacts: tuple[PlannedFileArtifact, ...],
    representations: RepresentationIndex,
    indexes: SemanticIndexes,
    bound: Mapping[str, BoundProvider] | None = None,
    provided: frozenset[str] = frozenset(),
) -> tuple[tuple[PlannedFileArtifact, ...], tuple[GeneratedDependency, ...]]:
    """Resolve each consumer's references to producer files.

    Producers come from the consumer's own pack (``imports``) or, through a bound slot, from a
    provider pack planned earlier (``need_imports``, decision 0014). For a slot the consumer's
    pack also ``provided``, subjects the bound pack lacks stay the consumer's own.
    """

    bound = bound or {}
    artifacts_by_identity: dict[FileIdentity, PlannedFileArtifact] = {
        artifact.identity: artifact for artifact in artifacts
    }
    per_file: dict[FileIdentity, list[GeneratedDependency]] = {
        artifact.identity: [] for artifact in artifacts
    }
    all_edges: list[GeneratedDependency] = []
    seen: set[tuple[RepresentationKey, RepresentationKey]] = set()

    def add_edge(
        consumer: PlannedRepresentation,
        producer: PlannedRepresentation,
        producer_artifacts: Mapping[FileIdentity, PlannedFileArtifact],
        slot: str | None,
    ) -> None:
        if len(producer.files) != 1:
            raise PlanningError(
                "planner.representation.ambiguous",
                (
                    f"template {producer.key.template!r} represents "
                    f"{producer.key.subject.stable_id!r} with {len(producer.files)} files; "
                    "generated dependency addressing requires exactly one file"
                ),
            )
        edge_key = (consumer.key, producer.key)
        if edge_key in seen:
            return
        seen.add(edge_key)
        producer_identity = producer.files[0]
        producer_artifact = producer_artifacts.get(producer_identity)
        if producer_artifact is None:
            raise PlanningError(
                "planner.representation.file_missing",
                (
                    f"representation for {producer.key.subject.stable_id!r} references "
                    "an unknown planned file"
                ),
            )
        edge = GeneratedDependency(
            consumer=consumer.key,
            producer=producer.key,
            producer_file=producer_identity,
            producer_path=producer_artifact.workspace_path,
            producer_symbols=producer.symbols,
            slot=slot,
        )
        all_edges.append(edge)
        for consumer_file in consumer.files:
            per_file[consumer_file].append(edge)

    reach_cache: dict[SubjectIdentity, frozenset[SubjectIdentity]] = {}
    for invocation in sorted(
        invocations,
        key=lambda item: (
            item.pack,
            item.template_key,
            item.identity.partition,
        ),
    ):
        if not invocation.imports and not invocation.need_imports:
            continue

        for consumer_subject in invocation.represented_subjects:
            consumer = representations.find(
                invocation.pack,
                invocation.template_key,
                consumer_subject,
            )
            if consumer is None:
                raise PlanningError(
                    "planner.representation.consumer_missing",
                    (
                        f"consumer template {invocation.template_key!r} has no representation "
                        f"entry for {consumer_subject.stable_id!r}"
                    ),
                )

            referenced = semantic_references(
                indexes.selection.resolve(consumer_subject), indexes.ir
            )
            covered: set[SubjectIdentity] = set()
            for producer_template in invocation.imports:
                targets = set(
                    _reachable(consumer_subject, indexes, reach_cache)
                    if producer_template in invocation.transitive_imports
                    else referenced
                )
                if producer_template in invocation.member_imports:
                    targets.add(consumer_subject)
                for target_subject in sorted(targets, key=lambda item: item.sort_key):
                    producer = representations.find(
                        invocation.pack,
                        producer_template,
                        target_subject,
                    )
                    if producer is None:
                        continue
                    covered.add(target_subject)
                    add_edge(consumer, producer, artifacts_by_identity, None)
                if producer_template in invocation.member_imports:
                    global_producer = _global_producer(
                        invocations, artifacts, invocation.pack, producer_template, consumer_subject
                    )
                    if global_producer is not None:
                        add_edge(consumer, global_producer, artifacts_by_identity, None)

            expected: dict[SubjectIdentity, str] = {}
            for slot in invocation.need_imports:
                provider = bound.get(slot)
                if provider is None:
                    continue  # an optional need the project left unbound
                subject_kinds = SLOT_SUBJECTS[cast(SlotName, slot)]
                transitive = f"need:{slot}" in invocation.transitive_imports
                target_subjects = set(
                    _reachable(consumer_subject, indexes, reach_cache) if transitive else referenced
                )
                if consumer_subject.subject in subject_kinds:
                    target_subjects.add(consumer_subject)
                for target_subject in sorted(target_subjects, key=lambda item: item.sort_key):
                    if target_subject.subject not in subject_kinds:
                        continue
                    if (
                        slot == "schema.entity.types"
                        and indexes.ir.schemas[target_subject.ref.removeprefix("#/schemas/")].role
                        != "entity"
                    ):
                        continue
                    # Transitive reach, and slots this pack also provides, link what exists.
                    if not transitive and slot not in provided:
                        expected.setdefault(target_subject, slot)
                    producer = next(
                        (
                            found
                            for template in provider.templates
                            if (
                                found := provider.representations.find(
                                    provider.pack, template, target_subject
                                )
                            )
                            is not None
                        ),
                        None,
                    )
                    if producer is None:
                        continue
                    covered.add(target_subject)
                    add_edge(consumer, producer, provider.artifacts, slot)

            uncovered = sorted(
                (subject for subject in expected if subject not in covered),
                key=lambda item: item.sort_key,
            )
            if uncovered:
                subject = uncovered[0]
                slot = expected[subject]
                raise PlanningError(
                    "planner.bind.uncovered_subject",
                    (
                        f"{invocation.pack!r} template {invocation.template_key!r} references "
                        f"{subject.stable_id!r} through slot {slot!r}, but pack "
                        f"{bound[slot].pack!r} doesn't generate it; widen that pack's selection "
                        "or bind another slot that covers it"
                    ),
                    source="usage",
                )

    for identity, dependencies in per_file.items():
        if not dependencies:
            continue
        artifact = artifacts_by_identity[identity]
        artifacts_by_identity[identity] = artifact.with_dependencies(
            tuple(sorted(dependencies, key=lambda item: item.sort_key))
        )

    updated = tuple(
        sorted(
            artifacts_by_identity.values(),
            key=lambda item: item.sort_key,
        )
    )
    return (
        updated,
        tuple(
            sorted(
                all_edges,
                key=lambda item: (
                    item.consumer.stable_id,
                    item.sort_key,
                ),
            )
        ),
    )
