"""A small library contract that exercises every feature the backend pack supports."""

from enum import Enum

from dryv.author import dryv
from dryv.author.http import (
    Http,
    Scope,
    body,
    cookie,
    header,
    path,
    query,
    query_object,
    respond,
)
from dryv.author.operation import Input, Operation
from dryv.author.schema import Field, Relation, Schema, relation
from dryv.author.schema import helpers as sh
from dryv.author.storage import Storage
from dryv.author.type import Parameter, Type

# Every route of the group is served below /library.
library = dryv.Group("library").facets(dryv.GroupFacets(http=Scope("/library")))
# One feature becomes one service and one router.
books = library.feature("Books")
# A second feature with no access requirement: its router takes no authorization hook.
shelf = library.feature("Shelf")


# Allowed values of a genre; becomes a StrEnum and a SQL CHECK.
class Genre(Enum):
    fiction = "fiction"
    history = "history"
    science = "science"


# Identifiers: a UUID in canonical text form.
Id = library.property("Id", dryv.Property.string.uuid())
# Plain bounded text.
Title = library.property("Title", dryv.Property.string().length(min=1, max=100))
# A format and several pattern rules, all enforced together.
Code = library.property(
    "Code",
    dryv.Property.string.slug()
    .length(min=4, max=20)
    .pattern(
        match=("[0-9]", "^[a-z]"),
        starts=("bk-", "ab-"),
        ends=("-x", "-y"),
        allow=("[0-9]{2}",),
        deny=("zz",),
    ),
)
# An e-mail address.
Email = library.property("Email", dryv.Property.string.email())
# A whole number with bounds.
Pages = library.property("Pages", dryv.Property.integer().range(min=1, max=5000))
# A non-negative price.
Price = library.property("Price", dryv.Property.number().range(min=0))
# A yes/no flag.
Flag = library.property("Flag", dryv.Property.boolean())
# A calendar date.
Day = library.property("Day", dryv.Property.temporal.date())
# The genre enum.
GenreValue = library.property("Genre", dryv.Property.enum(Genre))
# An exact literal.
Edition = library.property("Edition", dryv.Property.literal("hardcover"))
# A mapping from title to page count: both element types are preserved.
Scores = library.property("Scores", dryv.Property.record(Title, Pages))
# A fixed pair: both element types are preserved.
Pair = library.property("Pair", dryv.Property.tuple(Title, Pages))
# A generic container and one application of it.
Item = Parameter("Item")
Boxed = library.generic(
    "Boxed",
    parameters=(Item,),
    body=Type.object(
        {
            "value": Type.parameter(Item),
            "history": Type.parameter(Item).nullable().array(),
        },
        optional=("history",),
    ),
)
BoxedPages = library.property("BoxedPages", Boxed.apply(Type.ref(Pages)))


# A stored author.
@library.schema("Writer")
class Writer(Schema):
    id = Field(Id)
    email = Field(Email)
    name = Field(Title)

    @classmethod
    def facets(cls) -> sh.Facets:
        # Table "writers" with a primary key and a unique e-mail.
        return sh.Facets(storage=Storage("writers").identity(cls.id).unique(cls.email))


class Priced(dryv.Composite):
    price = Field(Price)
    listPrice = Field(Price)


PricedValue = library.property("Priced", dryv.Property.composite(Priced))


class Priceable(dryv.Context):
    value = dryv.slot(PricedValue)


# price <= listPrice, usable on any schema that has both fields.
WithinList = library.expression(
    "WithinList",
    contexts=Priceable,
    build=lambda context: dryv.expression.less_than_or_equal(
        context.field(Priceable.value).field(Priced.price),
        context.field(Priceable.value).field(Priced.listPrice),
    ),
)


# A stored book: relation, unique index, enum, defaults and an invariant.
@library.schema("Book")
class Book(Schema):
    id = Field(Id)
    writerId = Field(Id)
    code = Field(Code)
    title = Field(Title)
    genre = Field(GenreValue).default(Genre.fiction)
    pages = Field(Pages).default(100)
    price = Field(Price)
    listPrice = Field(Price)
    inStock = Field(Flag).default(True)
    archived = Field(Flag).default(False)
    motto = Field(Title).default('He said "hi" \\ it\'s fine')
    subtitle = Field(Title).nullable().default(None)

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (relation(cls.writerId, Writer.id, on_delete="restrict"),)

    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        return (
            dryv.Invariant(
                "priceWithinList", WithinList, message="price exceeds list price"
            ),
        )

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(
            storage=Storage("books").identity(cls.id).unique(cls.code).index(cls.title)
        )


# Sorts before Book but references it: tests table ordering.
@library.schema("Award")
class Award(Schema):
    id = Field(Id)
    bookId = Field(Id)
    name = Field(Title)

    @classmethod
    def relations(cls) -> tuple[Relation, ...]:
        return (relation(cls.bookId, Book.id, on_delete="cascade"),)

    @classmethod
    def facets(cls) -> sh.Facets:
        return sh.Facets(storage=Storage("awards").identity(cls.id))


# The four independent combinations of omittable and nullable.
@library.schema("Presence")
class Presence(Schema):
    requiredValue = Field(Title)
    requiredNullable = Field(Title).nullable()
    optionalValue = Field(Title).optional()
    optionalNullable = Field(Title).optional().nullable()


# Types whose element types must survive generation.
@library.schema("Shapes")
class Shapes(Schema):
    scores = Field(Scores)
    pair = Field(Pair)
    edition = Field(Edition)
    boxed = Field(BoxedPages)
    published = Field(Day)
    codes = Field(Code).array(min=1, max=3)


# Body of "create book".
@library.schema("BookCreate")
class BookCreate(Schema):
    writerId = Field(Id)
    code = Field(Code)
    title = Field(Title)
    price = Field(Price)
    listPrice = Field(Price)

    @classmethod
    def invariants(cls) -> tuple[dryv.Invariant, ...]:
        return (
            dryv.Invariant(
                "priceWithinList", WithinList, message="price exceeds list price"
            ),
        )


# Query parameters of "filter books".
@library.schema("BookFilter")
class BookFilter(Schema):
    genre = Field(GenreValue).optional()
    maxPages = Field(Pages).default(500)


# Declared failures; the HTTP status is chosen per operation.
BookNotFound = library.failure("BookNotFound", "BOOK_NOT_FOUND")
DuplicateCode = library.failure("DuplicateCode", "DUPLICATE_CODE", payload=BookCreate)

# A policy is a declaration only: the application's authorize hook enforces it.
Always = library.expression("Always", dryv.expression.value(True))
Librarian = library.policy("Librarian", rule=Always)

CreateBook = books.operation(
    "CreateBook",
    Operation(input=BookCreate, output=Book).authenticated().failures(DuplicateCode),
)
CreateBook.facets(
    dryv.OperationFacets(
        http=Http.post("/books")
        .input(CreateBook.input, body())
        .output(CreateBook.output, respond(201))
        .failure(DuplicateCode, status=409)
    )
)


class BookId(Input):
    id = Field(Id)


GetBook = books.operation(
    "GetBook", Operation(input=BookId, output=Book).failures(BookNotFound)
)
GetBook.facets(
    dryv.OperationFacets(
        http=Http.get("/books/{id}")
        .input(GetBook.input.field(BookId.id), path("id"))
        .output(GetBook.output, respond(200))
        .failure(BookNotFound, status=404)
    )
)


class SearchInput(Input):
    term = Field(Title)
    limit = Field(Pages)
    traceId = Field(Title)
    session = Field(Title)


SearchBooks = books.operation(
    "SearchBooks", Operation(input=SearchInput, output=Book, array=True)
)
SearchBooks.facets(
    dryv.OperationFacets(
        http=Http.get("/search")
        .input(SearchBooks.input.field(SearchInput.term), query("q"))
        .input(SearchBooks.input.field(SearchInput.limit), query("limit"))
        .input(SearchBooks.input.field(SearchInput.traceId), header("X-Trace-Id"))
        .input(SearchBooks.input.field(SearchInput.session), cookie("session"))
        .output(SearchBooks.output, respond(200))
    )
)

FilterBooks = books.operation(
    "FilterBooks", Operation(input=BookFilter, output=Book, array=True)
)
FilterBooks.facets(
    dryv.OperationFacets(
        http=Http.get("/books")
        .input(FilterBooks.input, query_object())
        .output(FilterBooks.output, respond(200))
    )
)


class RenameInput(Input):
    id = Field(Id)
    title = Field(Title)


RenameBook = books.operation(
    "RenameBook",
    Operation(input=RenameInput, output=Book)
    .requires(Librarian)
    .failures(BookNotFound),
)
RenameBook.facets(
    dryv.OperationFacets(
        http=Http.patch("/books/{id}")
        .input(RenameBook.input.field(RenameInput.id), path("id"))
        .input(RenameBook.input.field(RenameInput.title), body())
        .output(RenameBook.output, respond(200))
        .failure(BookNotFound, status=404)
    )
)

DeleteBook = books.operation("DeleteBook", Operation(input=BookId).requires(Librarian))
DeleteBook.facets(
    dryv.OperationFacets(
        http=Http.delete("/books/{id}").input(
            DeleteBook.input.field(BookId.id), path("id")
        )
    )
)

EchoShapes = shelf.operation("EchoShapes", Operation(input=Shapes, output=Shapes))
EchoShapes.facets(
    dryv.OperationFacets(
        http=Http.post("/shapes")
        .input(EchoShapes.input, body())
        .output(EchoShapes.output, respond(200))
    )
)
EchoPresence = shelf.operation(
    "EchoPresence", Operation(input=Presence, output=Presence)
)
EchoPresence.facets(
    dryv.OperationFacets(
        http=Http.post("/presence")
        .input(EchoPresence.input, body())
        .output(EchoPresence.output, respond(200))
    )
)

app = (
    dryv.App("library")
    .groups(library)
    .provides(
        CreateBook,
        GetBook,
        SearchBooks,
        FilterBooks,
        RenameBook,
        DeleteBook,
        EchoShapes,
        EchoPresence,
    )
)
