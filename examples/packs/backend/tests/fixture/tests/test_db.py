"""db/schema.sql, applied to a real SQLite file."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

SCHEMA = Path("_generated/db/schema.sql").read_text()

WRITER = "INSERT INTO writers (id, email, name) VALUES (?, ?, 'Ann')"
BOOK = (
    "INSERT INTO books (id, writer_id, code, title, price, list_price, genre) "
    "VALUES (?, ?, ?, 'Dune', ?, 10, ?)"
)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(tmp_path / "library.db")
    # Twice: the script only creates what is missing.
    connection.executescript(SCHEMA)
    connection.executescript(SCHEMA)
    connection.execute(WRITER, ("w1", "a@example.com"))
    connection.execute(BOOK, ("b1", "w1", "bk-1", 5, "fiction"))
    yield connection
    connection.close()


def test_tables_are_created_after_what_they_reference() -> None:
    order = [
        SCHEMA.index(f'CREATE TABLE IF NOT EXISTS "{name}"')
        for name in ("writers", "books", "awards")
    ]
    assert order == sorted(order)


def test_defaults(database: sqlite3.Connection) -> None:
    row = database.execute(
        "SELECT in_stock, archived, pages, motto, subtitle FROM books"
    ).fetchone()
    assert row == (1, 0, 100, 'He said "hi" \\ it\'s fine', None)


@pytest.mark.parametrize(
    ("statement", "values", "message"),
    [
        (BOOK, ("b2", "nobody", "bk-2", 5, "fiction"), "FOREIGN KEY"),
        (BOOK, ("b2", "w1", "bk-1", 5, "fiction"), "UNIQUE"),
        (WRITER, ("w2", "a@example.com"), "UNIQUE"),
        (BOOK, ("b1", "w1", "bk-2", 5, "fiction"), "UNIQUE"),
        (BOOK, ("b2", "w1", "bk-2", 5, "poetry"), "CHECK"),
        (BOOK, ("b2", "w1", "bk-2", 11, "fiction"), "chk_books_price_within_list"),
        (BOOK, ("b2", "w1", "bk-2", None, "fiction"), "NOT NULL"),
    ],
)
def test_violations_are_rejected(
    database: sqlite3.Connection,
    statement: str,
    values: tuple[str | int | None, ...],
    message: str,
) -> None:
    with pytest.raises(sqlite3.IntegrityError, match=message):
        database.execute(statement, values)


def test_delete_rules(database: sqlite3.Connection) -> None:
    database.execute(
        "INSERT INTO awards (id, book_id, name) VALUES ('a1', 'b1', 'Hugo')"
    )
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        database.execute("DELETE FROM writers")
    database.execute("DELETE FROM books")
    assert database.execute("SELECT count(*) FROM awards").fetchone() == (0,)
