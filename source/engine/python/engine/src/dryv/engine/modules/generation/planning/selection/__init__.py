"""Typed semantic selection indexing, matching, and partition planning."""

from .index import (
    IndexedSemanticSubject,
    OwnershipIndexes,
    SemanticIndexes,
    SemanticSelectionIndex,
    build_semantic_indexes,
    reference_name,
    subject_identity_from_ref,
    subject_identity_from_reference,
)
from .matching import (
    SubjectClassifierFacts,
    classifier_facts,
    failed_predicate,
    matched_subjects,
    matches_selection,
    validate_selection_capabilities,
)
from .partitions import plan_selection_partitions

__all__ = [
    "IndexedSemanticSubject",
    "OwnershipIndexes",
    "SemanticIndexes",
    "SemanticSelectionIndex",
    "SubjectClassifierFacts",
    "build_semantic_indexes",
    "classifier_facts",
    "failed_predicate",
    "matched_subjects",
    "matches_selection",
    "plan_selection_partitions",
    "reference_name",
    "subject_identity_from_ref",
    "subject_identity_from_reference",
    "validate_selection_capabilities",
]
