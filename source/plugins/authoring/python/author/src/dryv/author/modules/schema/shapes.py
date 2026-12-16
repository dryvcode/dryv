"""Standard shapes of a stored record, derived as named projections.

`shapes.create(Draft)`, `shapes.edit(Draft)` and `shapes.read(Draft)` are the projections `DraftCreate`, `DraftEdit` and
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


_named: dict[tuple[type[Schema], ProjectionPurpose, str], type[Schema]] = {}


def _register(
    owner: type[Schema],
    purpose: ProjectionPurpose,
    name: str,
    members: dict[str, Field[Any]],
    key: tuple[type[Schema], ProjectionPurpose, str],
    text: str,
) -> type[Schema]:
    registration = owner.registration
    facade = None if registration is None else registration.group.facade
    if registration is None or facade is None:
        raise AuthoringError(
            f"{owner.__name__} must be registered in a group before it derives a shape"
        )
    derived = type(name, (Schema,), members)
    shape = cast(
        "type[Schema]",
        cast("Any", facade).projection(name, source=owner, purpose=purpose, description=text)(
            derived
        ),
    )
    _named[key] = shape
    return shape


def _identity_names(owner: type[Schema]) -> tuple[str, ...]:
    """The identity fields a record declares in its own `facets()`."""
    facets = cast("Any", owner).facets() if "facets" in vars(owner) else None
    storage = None if facets is None else getattr(facets, "storage", None)
    names = None if storage is None else storage.raw.to_state().primary_key
    if not names:
        raise AuthoringError(
            f"{owner.__name__} declares no identity; write Storage().identity(...) to derive its key"
        )
    return tuple(names)


def derive_key(owner: type[Schema]) -> type[Schema]:
    """`<Record>Key`: just the identity fields of the record."""
    key = (owner, ProjectionPurpose.READ, "Key")
    if key in _named:
        return _named[key]
    names = _identity_names(owner)
    members = {name: Field.project(cast("Field[Any]", fields_of(owner)[name])) for name in names}
    text = f"{owner.__name__} key. Identity fields: {', '.join(names)}"
    return _register(owner, ProjectionPurpose.READ, f"{owner.__name__}Key", members, key, text)


def derive_query(owner: type[Schema], chosen: tuple[Field[Any], ...]) -> type[Schema]:
    """`<Record>Query`: the chosen fields, each optional, as the filters of a search."""
    if not chosen:
        raise AuthoringError("A query shape names at least one field")
    names = tuple(cast("FieldInfo", item).name for item in chosen)
    key = (owner, ProjectionPurpose.QUERY, "Query:" + ",".join(names))
    if key in _named:
        return _named[key]
    members = {
        name: Field.project(cast("Field[Any]", fields_of(owner)[name])).optional() for name in names
    }
    text = f"{owner.__name__} query. Optional filters: {', '.join(names)}"
    return _register(owner, ProjectionPurpose.QUERY, f"{owner.__name__}Query", members, key, text)


def create(owner: type[Schema]) -> type[Schema]:
    """`<Record>Create`: every field a caller may set when making one."""
    return derive(owner, ProjectionPurpose.CREATE)


def edit(owner: type[Schema]) -> type[Schema]:
    """`<Record>Edit`: the editable fields, each optional."""
    return derive(owner, ProjectionPurpose.EDIT)


def read(owner: type[Schema]) -> type[Schema]:
    """`<Record>Read`: every field a caller may see."""
    return derive(owner, ProjectionPurpose.READ)


def key(owner: type[Schema]) -> type[Schema]:
    """`<Record>Key`: just the identity fields of the record."""
    return derive_key(owner)


def query(owner: type[Schema], *fields: Field[Any]) -> type[Schema]:
    """`<Record>Query`: the chosen fields, each optional, as the filters of a search."""
    return derive_query(owner, fields)
