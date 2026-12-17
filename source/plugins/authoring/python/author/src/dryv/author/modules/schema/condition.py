"""`@condition`: a named fact about a record, written with ordinary comparisons.

```python
@condition
def live(cls):
    return (cls.archived_at == EMPTY) & (cls.expires_at > NOW)
```

`cls` is the record, so `cls.archived_at` is its field. The result is recorded as an expression
over the record (`value`), the same one an invariant uses, and `cls.live` is that expression:
`Unique(..., when=cls.live)` names it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Expression
    from dryv.author.modules.foundation.contexts import Context
    from dryv.author.modules.schema.fields import Schema


class _Empty:
    """The empty value of a field: null, or missing."""

    def __repr__(self) -> str:
        return "EMPTY"


class _Now:
    """The time of the request."""

    def __repr__(self) -> str:
        return "NOW"


EMPTY = _Empty()
NOW = _Now()

_OPERATORS = {
    "==": "equal",
    "!=": "not_equal",
    "<": "less_than",
    "<=": "less_than_or_equal",
    ">": "greater_than",
    ">=": "greater_than_or_equal",
}


class Cond:
    """A condition on a record; combine with `&`, `|` and `~`."""

    def __and__(self, other: object) -> Cond:
        return _All((self, _cond(other)))

    def __or__(self, other: object) -> Cond:
        return _Any((self, _cond(other)))

    def __invert__(self) -> Cond:
        return _Not(self)

    def __bool__(self) -> bool:
        raise TypeError("A condition cannot drive Python control flow; combine with & | ~")


def _cond(value: object) -> Cond:
    if not isinstance(value, Cond):
        raise AuthoringError("& | ~ combine conditions written with comparisons")
    return value


@dataclass(frozen=True, eq=False)
class _Compare(Cond):
    field: str
    operator: str
    value: object


@dataclass(frozen=True, eq=False)
class _All(Cond):
    parts: tuple[Cond, ...]


@dataclass(frozen=True, eq=False)
class _Any(Cond):
    parts: tuple[Cond, ...]


@dataclass(frozen=True, eq=False)
class _Not(Cond):
    part: Cond


class _RowField:
    def __init__(self, name: str) -> None:
        self.name = name

    def _compare(self, operator: str, value: object) -> Cond:
        if not isinstance(value, (_Empty, _Now, bool, int, float, str)):
            raise AuthoringError(
                f"{self.name} {operator} takes EMPTY, NOW or a plain value, not {type(value).__name__}"
            )
        return _Compare(self.name, operator, value)

    def __eq__(self, other: object) -> Cond:  # type: ignore[override]
        return self._compare("==", other)

    def __ne__(self, other: object) -> Cond:  # type: ignore[override]
        return self._compare("!=", other)

    def __lt__(self, other: object) -> Cond:
        return self._compare("<", other)

    def __le__(self, other: object) -> Cond:
        return self._compare("<=", other)

    def __gt__(self, other: object) -> Cond:
        return self._compare(">", other)

    def __ge__(self, other: object) -> Cond:
        return self._compare(">=", other)

    __hash__ = None  # type: ignore[assignment]


class _Row:
    """The record a condition is written against: an attribute is one of its fields."""

    def __init__(self, schema: type[Schema]) -> None:
        self._schema = schema

    def __getattr__(self, name: str) -> _RowField:
        from dryv.author.modules.schema.fields import fields_of

        if name not in fields_of(self._schema):
            raise AuthoringError(f"{self._schema.__name__} has no field {name!r}")
        return _RowField(name)


class condition:
    """Mark a class method as a condition on the record; see the module text."""

    def __init__(self, function: Callable[[Any], Cond]) -> None:
        self.function = function
        self.name = function.__name__
        self.handles: dict[type, Expression[Context]] = {}

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    def __get__(self, instance: object, owner: type | None = None) -> Expression[Context]:
        for base in (owner or type(instance)).__mro__:
            if base in self.handles:
                return self.handles[base]
        raise AuthoringError(
            f"condition {self.name!r} is used before its schema is registered; "
            "use it in rules() or a method, which run once the schema is registered"
        )

    def define(self, group: Any, schema: type[Schema]) -> None:
        """Record the condition as an expression over the record, in `group`."""
        from dryv.author.modules.foundation.contexts import Context as ContextBase
        from dryv.author.modules.foundation.contexts import expression as api
        from dryv.author.modules.foundation.contexts import slot
        from dryv.author.modules.schema.fields import fields_of

        tree = _cond(self.function(_Row(schema)))
        context: Any = type(
            f"{schema.__name__}{self.name.title().replace('_', '')}Context",
            (ContextBase,),
            {"value": slot(schema)},
        )
        known = fields_of(schema)

        def lower(env: Any, node: Cond) -> Any:
            if isinstance(node, _Compare):
                left = env.field(context.value).field(known[node.field])
                right = (
                    api.value(None)
                    if isinstance(node.value, _Empty)
                    else api.now()
                    if isinstance(node.value, _Now)
                    else api.value(cast("Any", node.value))
                )
                return getattr(api, _OPERATORS[node.operator])(left, right)
            if isinstance(node, _All):
                return api.all_of(*(lower(env, part) for part in node.parts))
            if isinstance(node, _Any):
                return api.any_of(*(lower(env, part) for part in node.parts))
            if isinstance(node, _Not):
                return api.not_(lower(env, node.part))
            raise AuthoringError("A condition is built from comparisons")

        name = f"{schema.__name__}{self.name.title().replace('_', '')}"
        self.handles[schema] = group.expression(
            name, contexts=context, build=lambda env: lower(env, tree)
        )


def define_conditions(group: Any, schema: type[Schema]) -> None:
    """Register every `@condition` the schema class writes, as an expression of `group`."""
    for item in vars(schema).values():
        if isinstance(item, condition):
            item.define(group, schema)
