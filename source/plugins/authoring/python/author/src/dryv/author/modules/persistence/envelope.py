"""Explicit read-result mappings into an already authored output schema."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeVar, overload

from dryv.author.contracts import QueryEnvelopeMember
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.schema.fields import Field, FieldInfo, ProjectionSchema, Schema

S = TypeVar("S", bound=Schema)
F = TypeVar("F", bound=Schema)


@dataclass(frozen=True, init=False)
class ReadEnvelope:
    rows: FieldInfo | None
    total: FieldInfo | None
    limit: FieldInfo | None
    offset: FieldInfo | None
    next: FieldInfo | None
    facets: FieldInfo | None
    pages: FieldInfo | None
    page: FieldInfo | None
    size: FieldInfo | None

    @overload
    def __init__(
        self,
        *,
        rows: Field[list[S]] | Field[S] | Field[S | None],
        total: Field[int] | None = None,
        limit: Field[int] | None = None,
        offset: Field[int] | None = None,
        next: Field[str] | Field[str | None] | None = None,
        facets: Field[F] | None = None,
        pages: Field[int] | None = None,
        page: Field[int] | None = None,
        size: Field[int] | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        *,
        rows: None = None,
        total: Field[int] | None = None,
        limit: Field[int] | None = None,
        offset: Field[int] | None = None,
        next: Field[str] | Field[str | None] | None = None,
        facets: Field[F] | None = None,
        pages: Field[int] | None = None,
        page: Field[int] | None = None,
        size: Field[int] | None = None,
    ) -> None: ...

    def __init__(
        self,
        *,
        rows: Field[list[S]] | Field[S] | Field[S | None] | None = None,
        total: Field[int] | None = None,
        limit: Field[int] | None = None,
        offset: Field[int] | None = None,
        next: Field[str] | Field[str | None] | None = None,
        facets: Field[F] | None = None,
        pages: Field[int] | None = None,
        page: Field[int] | None = None,
        size: Field[int] | None = None,
    ) -> None:
        if all(
            field is None for field in (rows, total, limit, offset, next, facets, pages, page, size)
        ):
            raise AuthoringError("Read envelope requires at least one mapping")
        object.__setattr__(self, "rows", rows)
        object.__setattr__(self, "total", total)
        object.__setattr__(self, "limit", limit)
        object.__setattr__(self, "offset", offset)
        object.__setattr__(self, "next", next)
        object.__setattr__(self, "facets", facets)
        object.__setattr__(self, "pages", pages)
        object.__setattr__(self, "page", page)
        object.__setattr__(self, "size", size)

    def _state(self, output: type[Schema] | ProjectionSchema) -> dict[str, QueryEnvelopeMember]:
        result: dict[str, QueryEnvelopeMember] = {}
        members: tuple[tuple[QueryEnvelopeMember, FieldInfo | None], ...] = (
            ("rows", self.rows),
            ("total", self.total),
            ("limit", self.limit),
            ("offset", self.offset),
            ("next", self.next),
            ("facets", self.facets),
            ("pages", self.pages),
            ("page", self.page),
            ("size", self.size),
        )
        for member, field in members:
            if field is None:
                continue
            if field.owner is not output:
                raise AuthoringError("Read envelope field belongs to another output schema")
            field.reference()
            if field.name in result:
                raise AuthoringError("Duplicate read envelope output field")
            result[field.name] = member
        return result
