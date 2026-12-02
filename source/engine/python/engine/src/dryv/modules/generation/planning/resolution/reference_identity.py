from __future__ import annotations

from dryv.contracts.semantic.foundation.refs import (
    Reference,
    ValueRef,
)
from dryv.modules.generation.planning.models import SubjectIdentity
from dryv.modules.generation.planning.selection.index import (
    subject_identity_from_ref,
)


def _add_reference(
    target: set[SubjectIdentity],
    reference: Reference | ValueRef,
) -> None:
    identity = subject_identity_from_ref(reference.ref)
    if identity is not None:
        target.add(identity)


def _add_raw_ref(target: set[SubjectIdentity], value: str | None) -> None:
    if value is None:
        return
    identity = subject_identity_from_ref(value)
    if identity is not None:
        target.add(identity)
