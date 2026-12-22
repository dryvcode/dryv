"""Typed lowering authoring construction."""

from __future__ import annotations

from dataclasses import replace

from dryv.author.contracts import (
    AuthorState,
    DeclarationIdentity,
    DeclRef,
    PolicyState,
    SchemaState,
)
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
from dryv.author.modules.snapshot.checks import check_failure_codes, check_guaranteed_context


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


def infer_owner_policies(
    state: AuthorState, completed: dict[DeclarationIdentity, SchemaState]
) -> dict[DeclarationIdentity, SchemaState]:
    """An owner written as a field alone takes the policy value named like it.

    A field that is a relation says whose the record is through the owned schema it points at, so
    it stays as it is. Any other takes the one policy slot with the field's name and property.
    """
    providers: dict[str, list[tuple[PolicyState, DeclRef]]] = {}
    for item in state.declarations:
        if isinstance(item.state, PolicyState) and item.state.context is not None:
            for slot in item.state.context.provides or {}:
                providers.setdefault(slot, []).append(
                    (item.state, DeclRef("policy", item.identity))
                )
    result = dict(completed)
    for identity, schema in completed.items():
        if not schema.owner or all(entry.policy is not None for entry in schema.owner):
            continue
        entries = []
        for entry in schema.owner:
            field = schema.fields.get(entry.field)
            if entry.policy is not None or field is None or field.relation is not None:
                entries.append(entry)
                continue
            found = [
                ref
                for policy, ref in providers.get(entry.field, ())
                if policy.context is not None
                and (policy.context.provides or {})[entry.field] == field.ref
            ]
            if len(found) != 1:
                raise AuthoringError(
                    f"owner {entry.field!r} names "
                    + ("no policy slot" if not found else f"{len(found)} policy slots")
                    + f" called {entry.field!r} of its type; write Owner({entry.field}, "
                    "Policy.field(Context.slot))"
                )
            entries.append(replace(entry, policy=found[0], name=entry.field))
        result[identity] = replace(schema, owner=tuple(entries))
    return result


def lower_snapshot(state: AuthorState, groups: tuple[SourceGroup, ...]) -> AuthorState:
    validate_expression_dependencies(state, groups)
    check_failure_codes(state)
    check_guaranteed_context(state)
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
    completed = infer_owner_policies(state, completed)
    lowered = replace(
        state,
        declarations=tuple(
            replace(item, state=completed[item.identity]) if item.identity in completed else item
            for item in state.declarations
        ),
    )
    validate_references(lowered)
    return detach_snapshot(lowered)
