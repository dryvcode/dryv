"""Projections written as classes: `@docs.projection(Draft) class DraftCreate: purpose = CREATE`.

The class says which fields of the source schema it takes (by its purpose, by `pick` or by
`roles`) and how each is changed (`modify`). The result is an ordinary named projection that packs
read like a hand-written one; every field records its source and the description records why a
field is in or out.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, cast

from dryv.author.contracts.foundation.vocabulary import ProjectionPurpose
from dryv.author.contracts.schema.projection import ProjectionUsageState
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.interface.facets import Named
from dryv.author.modules.schema.fields import Field, FieldInfo, FieldInspection, Schema, fields_of

_WORDS = frozenset({"purpose", "modify", "pick", "roles", "tags", "notes"})

# The filter operators a FIND projection offers as input fields, in the order they are written.
# `between` has two: `<field>_from` (greater-than-or-equal) and `<field>_to` (less-than-or-equal).
# `in` and `not-in` take a list: `<field>_in` and `<field>_not_in` are array inputs.
FIND_OPERATORS = (
    "equal",
    "not-equal",
    "in",
    "not-in",
    "contains",
    "starts-with",
    "ends-with",
    "greater-than",
    "greater-than-or-equal",
    "less-than",
    "less-than-or-equal",
)


_BETWEEN = (("_from", "greater-than-or-equal"), ("_to", "less-than-or-equal"))


def find_field_name(name: str, operator: str) -> str:
    """The input field of a filter: `title` for equal, else `title_contains`, `title_starts_with`."""
    return name if operator == "equal" else f"{name}_{operator.replace('-', '_')}"


class KeyPurpose:
    """The projection of the identity fields of a record; recorded as a `read` projection."""

    def __repr__(self) -> str:
        return "KEY"


KEY = KeyPurpose()


@dataclass(frozen=True)
class Drop:
    """Leaves a source field out of a projection: `drop(Draft.markdown)`."""

    field: FieldInfo


def drop(field: Field[Any]) -> Drop:
    return Drop(cast("FieldInfo", field))


def _origin_name(item: Field[Any], source: type[Schema]) -> str:
    origin = FieldInspection.origin(item.spec)
    if origin is None or not issubclass(source, origin[0]):
        raise AuthoringError(
            f"a modify item must be a field of {source.__name__}, written as "
            f"{source.__name__}.<field>"
        )
    return origin[1]


def _usage_change(handle: Field[Any], source: Field[Any]) -> ProjectionUsageState:
    """What a written change adds on top of its source field: optional and nullable, never undone."""
    usage = handle.usage
    before, after = source.spec, handle.spec
    if usage.optional is None and FieldInspection.optional_usage(
        after
    ) != FieldInspection.optional_usage(before):
        usage = replace(usage, optional=FieldInspection.optional_usage(after))
    if (
        usage.nullable is None
        and FieldInspection.nullable_usage(after)
        and not FieldInspection.nullable_usage(before)
    ):
        usage = replace(usage, nullable=True)
    return usage


def _is_out(purpose: ProjectionPurpose, field: FieldInfo) -> str | None:
    """Why a field is out of a derived shape, or None when it is in."""
    spec = field.spec
    role = FieldInspection.mutation_role(spec)
    if purpose in (ProjectionPurpose.CREATE, ProjectionPurpose.EDIT):
        if role in ("system", "context", "transition"):
            return f"role {role}"
        if FieldInspection.generated_usage(spec):
            return "generated"
    if purpose is ProjectionPurpose.EDIT and role == "fixed":
        return "role fixed"
    if purpose is ProjectionPurpose.READ and FieldInspection.hidden_usage(spec):
        return "role hidden"
    return None


def identity_names(owner: type[Schema]) -> tuple[str, ...]:
    from dryv.author.modules.persistence.storage import schema_facets

    storage = schema_facets(owner).storage
    names = None if storage is None else storage.raw.to_state().primary_key
    if not names:
        raise AuthoringError(
            f"{owner.__name__} declares no identity; write Storage().identity(...) to derive its key"
        )
    return tuple(names)


def _selected(
    source: type[Schema],
    purpose: ProjectionPurpose | KeyPurpose,
    pick: tuple[Field[Any], ...],
    roles: tuple[str, ...],
) -> tuple[dict[str, str], bool]:
    """(field name -> note on why it is in), and whether every field becomes optional."""
    fields = fields_of(source)
    chosen: dict[str, str] = {}
    optional = False
    if isinstance(purpose, KeyPurpose):
        for name in identity_names(source):
            chosen[name] = "in, identity"
    elif purpose is ProjectionPurpose.CUSTOM:
        if bool(pick) == bool(roles):
            raise AuthoringError("a CUSTOM projection names its fields with pick or with roles")
        if pick:
            for item in pick:
                chosen[_origin_name(item, source)] = "in, picked"
        else:
            for name, field in fields.items():
                if set(roles) & set(FieldInspection.role_words(field.spec)):
                    chosen[name] = "in, role"
    else:
        if pick or roles:
            raise AuthoringError("pick and roles belong to a CUSTOM projection")
        for name, field in fields.items():
            if purpose is ProjectionPurpose.FIND:
                if FieldInspection.find_filter(field.spec):
                    chosen[name] = "in, filter"
                continue
            reason = _is_out(purpose, field)
            if reason is None:
                chosen[name] = "in"
        optional = purpose in (ProjectionPurpose.EDIT, ProjectionPurpose.FIND)
    return chosen, optional


def derive_projection(
    source: type[Schema],
    holder: type,
    register: Callable[..., Callable[[type[Any]], type[Any]]],
) -> type[Schema]:
    """Build and register the projection a class writes."""
    for name, value in vars(holder).items():
        if name.startswith("_") or name in _WORDS:
            continue
        if not callable(value):
            raise AuthoringError(
                f"projection {holder.__name__} declares {name!r}, which is not a projection word"
            )
    purpose = getattr(holder, "purpose", ProjectionPurpose.CUSTOM)
    if not isinstance(purpose, (ProjectionPurpose, KeyPurpose)):
        raise AuthoringError("purpose is READ, CREATE, EDIT, FIND, CUSTOM or KEY")
    pick = tuple(getattr(holder, "pick", ()))
    roles = tuple(str(item) for item in getattr(holder, "roles", ()))
    modify = tuple(getattr(holder, "modify", ()))
    chosen, optional = _selected(source, purpose, pick, roles)
    fields = fields_of(source)
    changed: dict[str, Any] = {}
    for item in modify:
        if isinstance(item, Drop):
            name = _origin_name(cast("Field[Any]", item.field), source)
            new_name, handle = None, None
        elif isinstance(item, Named):
            handle = cast("Field[Any]", item.field)
            name = _origin_name(handle, source)
            new_name = item.name
        elif isinstance(item, Field):
            handle = item
            name = _origin_name(item, source)
            new_name = None
        else:
            raise AuthoringError("modify takes drop(...), named(...) or a changed field")
        if name in changed:
            raise AuthoringError(f"{name!r} is changed twice in {holder.__name__}")
        if name not in chosen:
            raise AuthoringError(
                f"{holder.__name__} changes {name!r}, which is not one of its fields"
            )
        if isinstance(item, Drop):
            changed[name] = item
            continue
        before = fields[name].spec.to_state()
        after = cast("Field[Any]", handle).spec.to_state()
        if new_name is None and before == after:
            raise AuthoringError(f"the change to {name!r} in {holder.__name__} does nothing")
        changed[name] = (new_name, handle)
    for item in pick:
        # A field written changed inside `pick` is a change like one listed in `modify`.
        picked = _origin_name(item, source)
        if picked not in changed and item.spec.to_state() != fields[picked].spec.to_state():
            changed[picked] = (None, item)
    notes: list[str] = []
    members: dict[str, Field[Any]] = {}
    find_map: dict[str, tuple[str, str]] = {}
    for name, why in chosen.items():
        change = changed.get(name)
        if isinstance(change, Drop):
            notes.append(f"{name}: out, dropped")
            continue
        if purpose is ProjectionPurpose.FIND:
            if change is not None:
                raise AuthoringError("modify is not available on a FIND projection")
            allowed = FieldInspection.find_operators(fields[name].spec)
            asked = [
                (find_field_name(name, operator), operator)
                for operator in FIND_OPERATORS
                if operator in allowed
            ]
            if "between" in allowed:
                asked.extend((f"{name}{suffix}", operator) for suffix, operator in _BETWEEN)
            for label, operator in asked:
                found = Field.project(cast("Field[Any]", fields[name]))
                found.spec = FieldInspection.filter_input(found.spec)
                found = found.optional()
                if operator in ("in", "not-in"):
                    found = found.array()
                found.source = cast("Field[Any]", fields[name])
                members[label] = found
                find_map[label] = (name, operator)
                notes.append(f"{label}: {why}, {operator}")
            continue
        member = Field.project(cast("Field[Any]", fields[name]))
        label = name
        if change is not None:
            new_name, handle = change
            if handle is not None:
                member.spec = FieldInspection.fresh(cast("Field[Any]", handle).spec)
                member.usage = _usage_change(
                    cast("Field[Any]", handle), cast("Field[Any]", fields[name])
                )
            if new_name is not None:
                label = new_name
        if optional:
            member = member.optional()
            member.source = cast("Field[Any]", fields[name])
        members[label] = member
        notes.append(f"{name}: {why}" + ("" if label == name else f" as {label}"))
    for name, field in fields.items():
        if name not in chosen and not isinstance(purpose, KeyPurpose):
            reason = _is_out(purpose, field) if isinstance(purpose, ProjectionPurpose) else None
            notes.append(f"{name}: out" + (f", {reason}" if reason else ""))
    if not members:
        raise AuthoringError(f"{holder.__name__} would have no fields")
    derived = type(holder.__name__, (Schema,), members)
    text = (
        (holder.__doc__.strip() + " " if holder.__doc__ else "")
        + f"{source.__name__} for {purpose if not isinstance(purpose, ProjectionPurpose) else purpose.value}. "
        + "; ".join(notes)
    )
    ir_purpose = ProjectionPurpose.READ if isinstance(purpose, KeyPurpose) else purpose
    result = cast(
        "type[Schema]",
        register(
            holder.__name__,
            source=source,
            purpose=ir_purpose,
            description=text,
            tags=tuple(str(item) for item in vars(holder).get("tags", ())),
            notes=tuple(vars(holder).get("notes", ())),
        )(derived),
    )
    if find_map:
        # Which source field and operator each input field of a FIND projection stands for.
        result.__dryv_find__ = find_map  # type: ignore[attr-defined]
    return result
