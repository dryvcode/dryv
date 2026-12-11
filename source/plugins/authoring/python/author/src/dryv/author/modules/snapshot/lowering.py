"""Typed lowering authoring construction."""

from __future__ import annotations

from dataclasses import replace

from dryv.author.contracts import AuthorState, DeclarationIdentity, SchemaState
from dryv.author.modules.composition.registration import SourceGroup
from dryv.author.modules.foundation.contexts import slots
from dryv.author.modules.foundation.core import AuthoringError, Ref
from dryv.author.modules.persistence.storage import (
    PendingReference,
    complete_storage,
    lower_schema,
)
from dryv.author.modules.schema.fields import Composite, schema_ref
from dryv.author.modules.schema.invariants import local_invariants
from dryv.author.modules.snapshot.capture import detach_snapshot, validate_references


def validate_expression_dependencies(state: AuthorState, groups: tuple[SourceGroup, ...]) -> None:
    reachable = {item.identity for item in state.declarations}
    for group in groups:
        for owner, dependency in group.expression_dependencies.items():
            if owner not in reachable:
                continue
            references = (
                []
                if dependency.context is None
                else [slot.reference().ref() for slot in slots(dependency.context).values()]
            )
            if dependency.output is not None:
                output = dependency.output
                references.append(
                    output.ref() if isinstance(output, Ref) else schema_ref(output).ref()
                )
            for field in dependency.sources:
                if field.owner is not None and issubclass(field.owner, Composite):
                    continue
                references.append(field.reference().schema)
            if any(ref.identity not in reachable for ref in references):
                raise AuthoringError(
                    "Expression contract references a registration outside the composed graph"
                )


def lower_snapshot(state: AuthorState, groups: tuple[SourceGroup, ...]) -> AuthorState:
    validate_expression_dependencies(state, groups)
    schemas = {
        raw.identity: schema for group in groups for schema, raw in group.schemas_by_class.items()
    }
    pending: dict[DeclarationIdentity, tuple[PendingReference, ...]] = {}
    local_states = {
        item.identity: lower_schema(
            schemas[item.identity],
            replace(item.state, invariants=local_invariants(schemas[item.identity], item.state)),
            pending,
        )
        for item in state.declarations
        if item.identity in schemas and isinstance(item.state, SchemaState)
    }
    completed = complete_storage(schemas, local_states, pending)
    lowered = replace(
        state,
        declarations=tuple(
            replace(item, state=completed[item.identity]) if item.identity in completed else item
            for item in state.declarations
        ),
    )
    validate_references(lowered)
    return detach_snapshot(lowered)
