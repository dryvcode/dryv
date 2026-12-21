"""Variants written inside a property class: `argument = Property.derive().pattern(...)`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.foundation.values import PropertySpec


@dataclass(frozen=True)
class Derivation:
    """The changes a variant makes to its parent, applied once the class's rule is known."""

    parent: Derivation | None = None
    changes: tuple[tuple[str, tuple[Any, ...], dict[str, Any]], ...] = ()

    def derive(self) -> Derivation:
        return Derivation(self)

    def __getattr__(self, name: str) -> Callable[..., Derivation]:
        if name.startswith("_"):
            raise AttributeError(name)

        def change(*args: Any, **kwargs: Any) -> Derivation:
            return Derivation(self.parent, (*self.changes, (name, args, kwargs)))

        return change

    def build(self, base: PropertySpec[Any]) -> PropertySpec[Any]:
        spec = (base if self.parent is None else self.parent.build(base)).derive()
        for name, args, kwargs in self.changes:
            method = getattr(spec, name, None)
            if method is None:
                raise AuthoringError(f"This property rule has no {name}()")
            spec = method(*args, **kwargs)
        return spec
