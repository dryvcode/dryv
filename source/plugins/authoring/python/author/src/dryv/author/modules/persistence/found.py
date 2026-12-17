"""A read parameter that `Read.find` derives from a FIND projection."""

from __future__ import annotations

from typing import Any, cast

from dryv.author.contracts import DeclRef
from dryv.author.modules.foundation.core import Ref
from dryv.author.modules.persistence.query import ParameterInfo, Parameters


class _Handle:
    """Answers `.ref()` like a registered declaration does."""

    def __init__(self, ref: DeclRef) -> None:
        self._ref = ref

    def ref(self) -> DeclRef:
        return self._ref


class FoundParameter(ParameterInfo):
    """An optional parameter of the type of a filtered field; left out, its filter is skipped."""

    def __init__(self, value: DeclRef, absent: str = "skip", *, array: bool = False) -> None:
        self._value = value
        self.name = ""
        self.owner: type[Parameters] | None = None
        self.optional = True
        self.absent: Any = absent
        self.array = array

    def __set_name__(self, owner: type[Parameters], name: str) -> None:
        self.owner, self.name = owner, name

    def reference(self) -> Ref:
        return cast("Ref", _Handle(self._value))
