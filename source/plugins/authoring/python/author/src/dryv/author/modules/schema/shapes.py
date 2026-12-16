"""Standard shapes of a stored record, derived as named projections.

`Draft.create`, `Draft.edit` and `Draft.read` are the projections `DraftCreate`, `DraftEdit` and
`DraftRead`: each field of the record is taken or left out by its role word, and the projection
description lists the reason for every field that is out. The shapes are ordinary projections, so
packs read them like any hand-written one.
"""

from __future__ import annotations

from typing import Any, cast

from dryv.author.contracts.foundation.vocabulary import ProjectionPurpose
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.schema.fields import Field, FieldInfo, FieldInspection, Schema, fields_of


def _reason(purpose: ProjectionPurpose, field: FieldInfo) -> str | None:
    """Why a field is out of a shape, or None when it is in."""
    spec = field.spec
    role = FieldInspection.mutation_role(spec)
    if purpose in (ProjectionPurpose.CREATE, ProjectionPurpose.EDIT):
        if role in ("system", "context", "transition"):
            return f"role {role}"
        if FieldInspection.generated_usage(spec):
            return "generated"
    if purpose is ProjectionPurpose.EDIT and role == "create-only":
        return "role create-only"
    if purpose is ProjectionPurpose.READ and FieldInspection.hidden_usage(spec):
        return "role hidden"
    return None


_derived: dict[tuple[type[Schema], ProjectionPurpose], type[Schema]] = {}


def derive(owner: type[Schema], purpose: ProjectionPurpose) -> type[Schema]:
    """The projection `<Record><Purpose>` of a registered record, made once."""
    key = (owner, purpose)
    if key in _derived:
        return _derived[key]
    registration = owner.registration
    if registration is None:
        raise AuthoringError(
            f"{owner.__name__} must be registered in a group before it derives a shape"
        )
    name = f"{owner.__name__}{purpose.value.capitalize()}"
    members: dict[str, Field[Any]] = {}
    notes: list[str] = []
    for field_name, field in fields_of(owner).items():
        reason = _reason(purpose, field)
        if reason is not None:
            notes.append(f"{field_name}: out, {reason}")
            continue
        value = Field.project(cast("Field[Any]", field))
        members[field_name] = value.optional() if purpose is ProjectionPurpose.EDIT else value
        notes.append(f"{field_name}: in")
    if not members:
        raise AuthoringError(f"{name} would have no fields")
    derived = type(name, (Schema,), members)
    text = f"{owner.__name__} for {purpose.value}. " + "; ".join(notes)
    facade = registration.group.facade
    if facade is None:
        raise AuthoringError(f"The group of {owner.__name__} has no public declaration scope")
    shape = cast(
        "type[Schema]",
        cast("Any", facade).projection(name, source=owner, purpose=purpose, description=text)(
            derived
        ),
    )
    _derived[key] = shape
    return shape
