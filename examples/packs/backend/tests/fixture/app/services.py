"""Handwritten in-memory implementations of the generated services."""

from _generated.api.failures import BookNotFound, DuplicateCode
from _generated.api.models import Book, BookCreate, BookFilter, Presence, Shapes
from _generated.api.routers import LibraryBooksService, LibraryShelfService

BOOK_ID = "00000000-0000-4000-8000-000000000001"
WRITER_ID = "00000000-0000-4000-8000-0000000000aa"


class Books(LibraryBooksService):
    """Keeps books in a dictionary and remembers the arguments of the last search."""

    def __init__(self) -> None:
        self.books: dict[str, Book] = {}
        self.last_search: tuple[str, int, str, str] | None = None
        self.last_filter: BookFilter | None = None

    async def create_book(self, *, input: BookCreate) -> Book:
        if any(book.code == input.code for book in self.books.values()):
            raise DuplicateCode(input, "that code is taken")
        book = Book(
            id=BOOK_ID,
            writer_id=input.writer_id,
            code=input.code,
            title=input.title,
            price=input.price,
            list_price=input.list_price,
        )
        self.books[book.id] = book
        return book

    async def delete_book(self, *, id: str) -> None:
        self.books.pop(id, None)

    async def filter_books(self, *, input: BookFilter) -> list[Book]:
        self.last_filter = input
        return [book for book in self.books.values() if book.pages <= input.max_pages]

    async def get_book(self, *, id: str) -> Book:
        if id not in self.books:
            raise BookNotFound()
        return self.books[id]

    async def rename_book(self, *, id: str, title: str) -> Book:
        book = await self.get_book(id=id)
        self.books[id] = book.model_copy(update={"title": title})
        return self.books[id]

    async def search_books(
        self, *, term: str, limit: int, trace_id: str, session: str
    ) -> list[Book]:
        self.last_search = (term, limit, trace_id, session)
        found = [book for book in self.books.values() if term in book.title]
        return found[:limit]


class Shelf(LibraryShelfService):
    """Returns what it receives."""

    async def echo_presence(self, *, input: Presence) -> Presence:
        return input

    async def echo_shapes(self, *, input: Shapes) -> Shapes:
        return input
