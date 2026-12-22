"""Generic schemas: `class Page[Item](Paged): items = Field(Item).array()` and `Page[PublisherCard]`.

A generic schema is a template. Registering it with `@group.schema` only remembers where it lives;
each specialization is an ordinary registered schema with its own fields, created once per
distinct arguments and named `<Item><Generic>` unless `Page.specialize(Item, name="SessionPage")`
gives a public name.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypeVar, cast

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.property import Property

if TYPE_CHECKING:
    from dryv.author.modules.schema.fields import Schema

HOME = "__dryv_generic_home__"
CACHE = "__dryv_specializations__"
ORIGIN = "__dryv_specialization__"


class UnboundParameter:
    """The target of a field written with a type parameter, until the schema is specialized."""

    def __init__(self, parameter: TypeVar) -> None:
        self.parameter = parameter

    def __call__(self) -> Any:
        raise AuthoringError(
            f"The type parameter {self.parameter.__name__} is not specialized; "
            "give a schema or a registered property, for example Page[PublisherCard]"
        )


def type_params(schema: type) -> tuple[TypeVar, ...]:
    return tuple(
        getattr(schema, "__type_params__", ()) or getattr(schema, "__parameters__", ()) or ()
    )


def is_generic(schema: type) -> bool:
    return bool(type_params(schema)) and HOME in vars(schema)


def is_unspecialized(schema: type) -> bool:
    return bool(type_params(schema)) and ORIGIN not in vars(schema)


def _argument_name(value: object) -> str | None:
    from dryv.author.modules.schema.fields import ProjectionSchema

    if isinstance(value, ProjectionSchema):
        return getattr(value.raw, "name", None)
    if isinstance(value, type):
        return value.__name__
    return None


def specialize(generic: type[Schema], arguments: tuple[object, ...], name: str | None) -> Any:
    from dryv.author.modules.schema.fields import (
        Field,
        FieldInspection,
        ProjectionSchema,
        Schema,
        schema_ref,
    )

    parameters = type_params(generic)
    if not parameters:
        raise AuthoringError(f"{generic.__name__} is not generic")
    if HOME not in vars(generic):
        raise AuthoringError(
            f"Register {generic.__name__} with group.schema before specializing it"
        )
    if len(arguments) != len(parameters):
        raise AuthoringError(
            f"{generic.__name__} takes {len(parameters)} type argument(s) "
            f"({', '.join(item.__name__ for item in parameters)}), not {len(arguments)}"
        )
    for argument in arguments:
        if isinstance(argument, TypeVar):
            raise AuthoringError(
                f"{generic.__name__} cannot be specialized by the unresolved parameter "
                f"{argument.__name__}; give a schema or a registered property"
            )
        if isinstance(argument, type) and issubclass(argument, Schema):
            if is_unspecialized(argument) and type_params(argument):
                raise AuthoringError(f"{argument.__name__} is generic; specialize it first")
        elif not isinstance(argument, (Property, ProjectionSchema)):
            raise AuthoringError(
                f"{generic.__name__} takes schemas or registered properties as arguments, "
                f"not {argument!r}"
            )
    cache: list[tuple[tuple[object, ...], str | None, type[Schema]]] = (
        vars(generic).get(CACHE) or []
    )
    for known, known_name, concrete in cache:
        if (
            known_name == name
            and len(known) == len(arguments)
            and all(left is right for left, right in zip(known, arguments, strict=True))
        ):
            return concrete
    chosen = name
    if chosen is None:
        parts = [_argument_name(item) for item in arguments]
        if any(part is None for part in parts):
            raise AuthoringError(
                f"Name this specialization: {generic.__name__}.specialize(..., name='...')"
            )
        chosen = "".join(str(part) for part in parts) + generic.__name__
    substitutions = dict(zip(parameters, arguments, strict=True))
    body: dict[str, Any] = {"__doc__": generic.__doc__, "__module__": generic.__module__}
    for key, value in vars(generic).items():
        if key.startswith("__") or key in {"registration", HOME, CACHE}:
            continue
        if isinstance(value, Field):
            spec = FieldInspection.fresh(value.spec)
            spec._origin = None
            shape = value._shape
            target = spec._target
            if isinstance(target, UnboundParameter):
                argument = substitutions[target.parameter]
                if isinstance(argument, Property):
                    spec._target = argument.ref
                    shape = argument._shape
                else:
                    placed = cast("type[Schema] | ProjectionSchema", argument)
                    spec._target = lambda item=placed: schema_ref(item)
                    shape = placed
            copy_: Field[Any] = Field._from_spec(spec, source=value.source, shape=shape)
            copy_.usage = value.usage
            body[key] = copy_
        else:
            body[key] = value
    parent = next(
        (item for item in generic.__bases__ if isinstance(item, type) and issubclass(item, Schema)),
        Schema,
    )
    meta: Any = type(generic)
    created: type[Schema] = meta(chosen, (parent,), body)
    setattr(created, ORIGIN, (generic, arguments))
    home = vars(generic)[HOME]
    home._register_specialization(chosen, created)
    cache.append((arguments, name, created))
    setattr(generic, CACHE, cache)
    return created
