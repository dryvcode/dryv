"""Reusable field capabilities: `FieldFind`, `FieldPolicy` and `FieldTemplate`."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from dryv.author.contracts.foundation.vocabulary import Filter, FilterSet, Selection, require_choice
from dryv.author.modules.foundation.core import AuthoringError

if TYPE_CHECKING:
    from dryv.author.modules.behavior.handles import Policy
    from dryv.author.modules.foundation.contexts import Context
    from dryv.author.modules.schema.fields import Field

_UNSET: Any = object()


@dataclass(frozen=True)
class FieldFind:
    """Immutable query options shared by fields: `SEARCHABLE = find(filter=(EQUAL,), sort=True)`.

    Calling a rule returns a new rule with only the given options changed:
    `SEARCHABLE(sort=False)`.
    """

    filter: tuple[Filter, ...] | FilterSet | None = None
    sort: bool = False
    search: bool = False
    allow_nested: bool = False
    select: Selection | None = None

    def __post_init__(self) -> None:
        if isinstance(self.filter, Sequence) and not isinstance(self.filter, str):
            object.__setattr__(
                self, "filter", tuple(require_choice(item, Filter) for item in self.filter)
            )
        if self.select is not None:
            require_choice(self.select, Selection)

    def __call__(
        self,
        *,
        filter: Sequence[Filter] | FilterSet | None = _UNSET,
        sort: bool = _UNSET,
        search: bool = _UNSET,
        allow_nested: bool = _UNSET,
        select: Selection | None = _UNSET,
    ) -> FieldFind:
        changes = {
            key: value
            for key, value in (
                ("filter", filter),
                ("sort", sort),
                ("search", search),
                ("allow_nested", allow_nested),
                ("select", select),
            )
            if value is not _UNSET
        }
        return replace(self, **changes)  # type: ignore[arg-type]


def find(
    *,
    filter: Sequence[Filter] | FilterSet | None = None,
    sort: bool = False,
    search: bool = False,
    allow_nested: bool = False,
    select: Selection | None = None,
) -> FieldFind:
    """The lowercase factory; it returns the same rule as `FieldFind(...)`."""
    return FieldFind(
        None if filter is None or isinstance(filter, FilterSet) else tuple(filter),
        sort,
        search,
        allow_nested,
        select,
    )


@dataclass(frozen=True)
class FieldPolicy:
    """The policies that read and write a field, shared by several fields."""

    read: Policy[Context] | None = None
    write: Policy[Context] | None = None

    def __post_init__(self) -> None:
        if self.read is None and self.write is None:
            raise AuthoringError("FieldPolicy needs a read policy, a write policy or both")


class FieldTemplate:
    """Common modifiers recorded once and applied to a chosen property: `template(Name)`."""

    def __init__(self, steps: tuple[tuple[str, tuple[Any, ...], dict[str, Any]], ...] = ()) -> None:
        self._steps = steps

    def __getattr__(self, name: str) -> Callable[..., FieldTemplate]:
        if name.startswith("_") or name in {"unknown", "dynamic", "project", "geometry"}:
            raise AttributeError(name)

        def record(*args: Any, **kwargs: Any) -> FieldTemplate:
            return FieldTemplate((*self._steps, (name, args, kwargs)))

        return record

    def __call__(self, value: Any) -> Field[Any]:
        from dryv.author.modules.schema.fields import Field

        result: Field[Any] = Field(value)
        for name, args, kwargs in self._steps:
            result = getattr(result, name)(*args, **kwargs)
        return result
