"""SQLite access. The tables come from the generated schema."""

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

# Written by Dryv from the `storage(...)` facets in contracts/author.ts.
SCHEMA = Path(__file__).resolve().parent.parent / "_generated" / "db" / "schema.sql"


class Database:
    """One SQLite file. Every use opens its own connection."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def create_tables(self) -> None:
        """The script only creates what is missing, so it is safe on every start."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        """A transaction: committed on success, rolled back on an exception."""
        connection = sqlite3.connect(self._path)
        connection.row_factory = sqlite3.Row
        # SQLite enforces foreign keys only when each connection asks for it.
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()
