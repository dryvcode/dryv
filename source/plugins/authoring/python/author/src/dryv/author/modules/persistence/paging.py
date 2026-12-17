"""How an operation pages its read: a style that points at fields of the schemas it already has."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypeVar, cast

from dryv.author.contracts import OperationPagingState
from dryv.author.modules.foundation.core import AuthoringError
from dryv.author.modules.persistence.envelope import ReadEnvelope
from dryv.author.modules.persistence.query import Parameter, parameters
from dryv.author.modules.persistence.reads import Read
from dryv.author.modules.schema.fields import Field, FieldInfo, Schema

S = TypeVar("S", bound=Schema)


def _bounds(default: int | None, most: int) -> None:
    if isinstance(most, bool) or not isinstance(most, int) or most <= 0:
        raise AuthoringError("A paging style needs a positive most")
    if default is not None and (
        isinstance(default, bool) or not isinstance(default, int) or not 0 < default <= most
    ):
        raise AuthoringError("The default page size is positive and at most most")


@dataclass(frozen=True, init=False)
class Keyset:
    """Page by an opaque cursor: `Keyset(after=Paging.after, limit=Paging.limit, items=Page.items,
    next=Page.next, default=20, most=100)`.

    `after` and `limit` are fields of the operation input, `items` and `next` fields of its
    output. Each input field names the read parameter of the same name.
    """

    after: FieldInfo
    limit: FieldInfo
    items: FieldInfo
    next: FieldInfo
    default: int | None
    most: int

    def __init__(
        self,
        *,
        after: Field[str] | Field[str | None],
        limit: Field[int] | Field[int | None],
        items: Field[list[S]],
        next: Field[str] | Field[str | None],
        most: int,
        default: int | None = None,
    ) -> None:
        _bounds(default, most)
        object.__setattr__(self, "after", after)
        object.__setattr__(self, "limit", limit)
        object.__setattr__(self, "items", items)
        object.__setattr__(self, "next", next)
        object.__setattr__(self, "default", default)
        object.__setattr__(self, "most", most)


@dataclass(frozen=True, init=False)
class Offset:
    """Page by position: `Offset(offset=Paging.offset, limit=Paging.limit, items=Page.items,
    total=Page.total, echo_limit=Page.limit, echo_offset=Page.offset, default=20, most=100)`.
    `total`, `echo_limit` and `echo_offset` are optional output fields: the count, and the page size
    and position that were used."""

    offset: FieldInfo
    limit: FieldInfo
    items: FieldInfo
    total: FieldInfo | None
    echo_limit: FieldInfo | None
    echo_offset: FieldInfo | None
    default: int | None
    most: int

    def __init__(
        self,
        *,
        offset: Field[int] | Field[int | None],
        limit: Field[int] | Field[int | None],
        items: Field[list[S]],
        most: int,
        total: Field[int] | None = None,
        echo_limit: Field[int] | None = None,
        echo_offset: Field[int] | None = None,
        default: int | None = None,
    ) -> None:
        _bounds(default, most)
        object.__setattr__(self, "offset", offset)
        object.__setattr__(self, "limit", limit)
        object.__setattr__(self, "items", items)
        object.__setattr__(self, "total", total)
        object.__setattr__(self, "echo_limit", echo_limit)
        object.__setattr__(self, "echo_offset", echo_offset)
        object.__setattr__(self, "default", default)
        object.__setattr__(self, "most", most)


@dataclass(frozen=True, init=False)
class Pages:
    """Page by page number, counted from 1: `Pages(page=Paging.page, size=Paging.size,
    items=Page.items, total=Page.total, pages=Page.pages, echo_page=Page.page,
    echo_size=Page.size, default=20, most=100)`.

    `total` is the row count and `pages` the page count; `echo_page` and `echo_size` are the page
    and size that were used. All four are optional output fields.
    """

    page: FieldInfo
    size: FieldInfo
    items: FieldInfo
    total: FieldInfo | None
    pages: FieldInfo | None
    echo_page: FieldInfo | None
    echo_size: FieldInfo | None
    default: int | None
    most: int

    def __init__(
        self,
        *,
        page: Field[int] | Field[int | None],
        size: Field[int] | Field[int | None],
        items: Field[list[S]],
        most: int,
        total: Field[int] | None = None,
        pages: Field[int] | None = None,
        echo_page: Field[int] | None = None,
        echo_size: Field[int] | None = None,
        default: int | None = None,
    ) -> None:
        _bounds(default, most)
        object.__setattr__(self, "page", page)
        object.__setattr__(self, "size", size)
        object.__setattr__(self, "items", items)
        object.__setattr__(self, "total", total)
        object.__setattr__(self, "pages", pages)
        object.__setattr__(self, "echo_page", echo_page)
        object.__setattr__(self, "echo_size", echo_size)
        object.__setattr__(self, "default", default)
        object.__setattr__(self, "most", most)


PageStyle = Keyset | Offset | Pages


def _parameter(read: Read, field: FieldInfo) -> Parameter[Any]:
    declared = {} if read.parameters is None else parameters(read.parameters)
    found = declared.get(field.name)
    if not isinstance(found, Parameter):
        raise AuthoringError(
            f"paging names the input field {field.name!r}, but the read declares no "
            "parameter of that name"
        )
    return found


def apply_paging(style: PageStyle, read: Read) -> ReadEnvelope:
    """Configure the read's paging from the style and return the output mapping it implies."""
    if isinstance(style, Keyset):
        read.keyset(
            limit=_parameter(read, style.limit),
            after=cast("Parameter[str]", _parameter(read, style.after)),
            maximum=style.most,
            default=style.default,
        )
        return ReadEnvelope(
            rows=cast("Field[list[Schema]]", style.items), next=cast("Field[str]", style.next)
        )
    if isinstance(style, Pages):
        read.pages(
            page=_parameter(read, style.page),
            size=_parameter(read, style.size),
            maximum=style.most,
            default=style.default,
        )

        def optional(field: FieldInfo | None) -> Field[int] | None:
            return None if field is None else cast("Field[int]", field)

        return ReadEnvelope(
            rows=cast("Field[list[Schema]]", style.items),
            total=optional(style.total),
            pages=optional(style.pages),
            page=optional(style.echo_page),
            size=optional(style.echo_size),
        )
    read.page(
        limit=_parameter(read, style.limit),
        offset=_parameter(read, style.offset),
        maximum=style.most,
        default=style.default,
    )
    return ReadEnvelope(
        rows=cast("Field[list[Schema]]", style.items),
        total=None if style.total is None else cast("Field[int]", style.total),
        limit=None if style.echo_limit is None else cast("Field[int]", style.echo_limit),
        offset=None if style.echo_offset is None else cast("Field[int]", style.echo_offset),
    )


def operation_paging(style: PageStyle) -> OperationPagingState:
    """The paging of a handwritten list, as the input and output fields it names."""

    def names(**roles: FieldInfo | None) -> dict[str, str]:
        return {role: field.name for role, field in roles.items() if field is not None}

    if isinstance(style, Keyset):
        return OperationPagingState(
            kind="keyset",
            inputs=names(after=style.after, limit=style.limit),
            outputs=names(items=style.items, next=style.next),
            max_limit=style.most,
            default_limit=style.default,
        )
    if isinstance(style, Pages):
        return OperationPagingState(
            kind="pages",
            inputs=names(page=style.page, size=style.size),
            outputs=names(
                items=style.items,
                total=style.total,
                pages=style.pages,
                page=style.echo_page,
                size=style.echo_size,
            ),
            max_limit=style.most,
            default_limit=style.default,
        )
    return OperationPagingState(
        kind="offset",
        inputs=names(offset=style.offset, limit=style.limit),
        outputs=names(
            items=style.items,
            total=style.total,
            limit=style.echo_limit,
            offset=style.echo_offset,
        ),
        max_limit=style.most,
        default_limit=style.default,
    )
