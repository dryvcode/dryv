from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import Field, field_validator, model_validator

from dryv.engine.contracts.semantic.foundation.common import (
    ContractModel,
)
from dryv.engine.contracts.semantic.foundation.refs import (
    ExpressionRef,
    SchemaRef,
)

from .schema_invariants import SchemaInvariant as SchemaInvariant

IndexMethod: TypeAlias = Literal["btree", "gist", "gin", "brin", "hash"]


class SchemaStorageIndex(ContractModel):
    description: str | None = None
    fields: list[str] = Field(min_length=1)
    unique: Literal[True] | None = None
    nulls_not_distinct: Literal[True] | None = None
    name: str | None = Field(default=None, min_length=1)
    where: ExpressionRef | None = None
    method: IndexMethod | None = None
    operator_class: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*$")
    """An index operator class (for example a pattern or trigram class), applied to every column."""
    text_search: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*$")
    """A full-text index: the text-search configuration the single text column is parsed with. Needs a gin
    or gist index over one field."""

    @field_validator("method", mode="after")
    @classmethod
    def omit_default_method(cls, value: IndexMethod | None) -> IndexMethod | None:
        return None if value == "btree" else value

    @model_validator(mode="after")
    def validate_null_equality(self) -> SchemaStorageIndex:
        if self.nulls_not_distinct and not self.unique:
            raise ValueError("nulls_not_distinct requires a unique index")
        if self.text_search is not None:
            if self.method not in ("gin", "gist") or len(self.fields) != 1 or self.unique:
                raise ValueError(
                    "a full-text index needs method gin or gist, one field and no unique flag"
                )
            if self.operator_class is not None:
                raise ValueError("a full-text index cannot also name an operator class")
        return self

    def signature(
        self,
    ) -> tuple[tuple[str, ...], bool, bool, IndexMethod, str | None, str | None, str | None]:
        return (
            tuple(self.fields),
            bool(self.unique),
            bool(self.nulls_not_distinct),
            self.method or "btree",
            self.where.ref if self.where else None,
            self.operator_class,
            self.text_search,
        )

    @field_validator("fields")
    @classmethod
    def validate_fields(cls, value: list[str]) -> list[str]:
        if any(not field for field in value):
            raise ValueError("storage index fields must not be empty")
        if len(set(value)) != len(value):
            raise ValueError("storage index fields must be unique")
        return value


class SchemaStorageLookup(ContractModel):
    """How records are looked up: the fields a read filters by and the order it returns them in.

    Intent only. A pack chooses the index, sort key or partition that serves it.
    """

    description: str | None = None
    by: list[str] = Field(min_length=1)
    order: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_fields(self) -> SchemaStorageLookup:
        for label, names in (("by", self.by), ("order", self.order)):
            if any(not name for name in names):
                raise ValueError(f"storage lookup {label} fields must not be empty")
            if len(set(names)) != len(names):
                raise ValueError(f"storage lookup {label} fields must be unique")
        return self

    def signature(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        return (tuple(self.by), tuple(self.order))


class SchemaStorageConstraint(ContractModel):
    """A named storage-level rule that is not a column check or an index.

    ``no-overlap``: rows sharing the same ``scope`` values (null equals null) must not have overlapping
    half-open windows ``[start, end)``; a null ``end`` is an open window.

    ``acyclic``: following the self-referencing ``field`` from any row must never return to that row.

    ``same-as``: where the self-referencing ``field`` is set, the referenced row must have equal values
    for every ``match`` field.
    """

    description: str | None = None
    name: str = Field(min_length=1)
    kind: Literal["no-overlap", "acyclic", "same-as", "references"]
    scope: list[str] = Field(default_factory=list)
    start: str | None = Field(default=None, min_length=1)
    end: str | None = Field(default=None, min_length=1)
    field: str | None = Field(default=None, min_length=1)
    match: list[str] = Field(default_factory=list)
    fields: list[str] = Field(default_factory=list)
    target: SchemaRef | None = None
    target_fields: list[str] = Field(default_factory=list)
    where: ExpressionRef | None = None
    """no-overlap only: the rows the rule applies to (a boolean expression over `value`)."""

    @field_validator("scope", "match", "fields", "target_fields")
    @classmethod
    def validate_field_lists(cls, value: list[str]) -> list[str]:
        if any(not field for field in value):
            raise ValueError("storage constraint field names must not be empty")
        if len(set(value)) != len(value):
            raise ValueError("storage constraint field names must be unique")
        return value

    @model_validator(mode="after")
    def validate_kind(self) -> SchemaStorageConstraint:
        window = (self.start is not None, self.end is not None)
        if self.where is not None and self.kind != "no-overlap":
            raise ValueError("only no-overlap constraints take where")
        if self.kind == "references":
            if (
                not self.fields
                or self.target is None
                or len(self.fields) != len(self.target_fields)
                or any((*window, self.field, self.scope, self.match))
            ):
                raise ValueError(
                    "references constraints require fields, target and an equal number of target_fields only"
                )
            return self
        if self.fields or self.target is not None or self.target_fields:
            raise ValueError(f"{self.kind} constraints do not take fields, target or target_fields")
        if self.kind == "no-overlap":
            if window != (True, True) or self.field is not None or self.match:
                raise ValueError(
                    "no-overlap constraints require start and end only (plus optional scope)"
                )
        else:
            if any(window) or self.scope:
                raise ValueError(f"{self.kind} constraints do not take scope, start or end")
            if self.field is None:
                raise ValueError(f"{self.kind} constraints require field")
            if self.kind == "acyclic" and self.match:
                raise ValueError("acyclic constraints do not take match")
            if self.kind == "same-as" and not self.match:
                raise ValueError("same-as constraints require at least one match field")
        return self


def check_renames(renamed_from: dict[str, str | None]) -> None:
    """A field's previous name is gone from its Schema and belongs to one field only."""
    previous = [name for name in renamed_from.values() if name]
    if len(set(previous)) != len(previous):
        raise ValueError("two fields cannot be renamed from the same field")
    if existing := sorted(set(previous) & set(renamed_from)):
        raise ValueError(f"renamed_from must not name a current field: {', '.join(existing)}")
