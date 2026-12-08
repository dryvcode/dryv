"""Field-handle selections over canonical purpose-driven projections."""

from __future__ import annotations

from copy import deepcopy
from typing import Literal, Self, TypeVar

import dryv_author as author
from dryv_author.state import FieldArrayState

from .capture import references
from .contexts import Context
from .contracts import Policy
from .foundation import FieldInfo, Schema, schema_ref
from .vocabulary import ProjectionPurpose, require_choice

C = TypeVar("C", bound=Context)


class ProjectionDeclaration(author.schemas.Projection):
    def policies(self, *values: author.Ref) -> Self:
        super().policies(*values)
        if not values:
            self._policies = None
        return self


class Projection:
    def __init__(self, source: type[Schema]) -> None:
        self.source = source
        self.raw = ProjectionDeclaration(schema_ref(source))
        self.renames: dict[str, str] = {}
        self.selection: Literal["pick", "omit"] | None = None

    def names(self, fields: tuple[FieldInfo, ...]) -> tuple[str, ...]:
        for field in fields:
            field.reference()
            if field.owner is not self.source:
                raise author.AuthoringError("Projection field belongs to a different source")
        names = tuple(field.name for field in fields)
        if len(set(names)) != len(names):
            raise author.AuthoringError("Projection fields must be unique")
        return names

    def purpose(self, value: ProjectionPurpose) -> Self:
        require_choice(value, ProjectionPurpose)
        self.raw.purpose(value.value)
        return self

    def pick(self, *fields: FieldInfo) -> Self:
        return self.select("pick", fields)

    def omit(self, *fields: FieldInfo) -> Self:
        return self.select("omit", fields)

    def select(self, kind: Literal["pick", "omit"], fields: tuple[FieldInfo, ...]) -> Self:
        if not fields:
            raise author.AuthoringError("Projection selection requires at least one field")
        if self.selection is not None and self.selection != kind:
            raise author.AuthoringError("Projection cannot combine pick and omit")
        names = self.names(fields)
        if kind == "pick":
            self.raw.pick(*names)
        else:
            self.raw.omit(*names)
        self.selection = kind
        return self

    def rename(self, field: FieldInfo, name: str) -> Self:
        self.names((field,))
        renamed = dict(self.renames)
        if (
            any(output == name and source != field.name for source, output in renamed.items())
            or not name.strip()
        ):
            raise author.AuthoringError("Projection rename must have unique nonempty output names")
        renamed[field.name] = name
        self.raw.rename(renamed)
        self.renames = renamed
        return self

    def usage(
        self,
        field: FieldInfo,
        *,
        optional: bool | None = None,
        nullable: bool | None = None,
        array: Literal[False] | FieldArrayState | None = None,
    ) -> Self:
        self.names((field,))
        self.raw.usage(field.name, optional=optional, nullable=nullable, array=array)
        return self

    def policies(self, *values: Policy[C]) -> Self:
        self.raw.policies(*(item.ref for item in values))
        return self

    def snapshot(self) -> author.schemas.Projection:
        self.raw.to_state()  # Require purpose before registration, never default to read.
        return deepcopy(
            self.raw, {id(item.identity): item.identity for item in references(self.raw.to_state())}
        )
