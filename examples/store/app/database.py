"""SQLite: connections, transactions and demo data. All SQL values are bound parameters."""

import sqlite3
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

# The table definitions are generated from the contract's storage facets. Both
# applications generate the same file because they share the schemas.
SCHEMA = Path(__file__).parents[1] / "_generated/shop/db/schema.sql"


def demo_id(name: str) -> str:
    """A stable UUID for a seeded row, so tests and links survive a reset."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"dryv-example-store/{name}"))


# DEMO DATA. id key, name, e-mail, role, private staff note.
PEOPLE = [
    ("ada", "Ada Lovelace", "ada@example.com", "customer", "Prefers paper bags"),
    ("grace", "Grace Hopper", "grace@example.com", "customer", None),
    ("sam", "Sam Staff", "sam@example.com", "staff", None),
]

# sku, name, description, category, price, list price, stock.
PRODUCTS = [
    ("mug-ink", "Ink Mug", "Deep blue stoneware, 350 ml.", "kitchen", 1400, 1800, 12),
    (
        "mug-sand",
        "Sand Mug",
        "Matte glaze, sits well in the hand.",
        "kitchen",
        1400,
        1400,
        3,
    ),
    ("board-oak", "Oak Board", "A solid chopping board.", "kitchen", 3200, 3900, 5),
    ("tea-tin", "Tea Tin", "Keeps leaves fresh.", "kitchen", 900, 900, 0),
    (
        "notebook-a5",
        "A5 Notebook",
        "Dotted pages that lie flat.",
        "stationery",
        1100,
        1300,
        25,
    ),
    ("pen-brass", "Brass Pen", "Gets better with age.", "stationery", 2400, 2400, 8),
    ("pencil-set", "Pencil Set", "Six cedar pencils.", "stationery", 700, 900, 40),
    ("desk-pad", "Desk Pad", "A large felt pad.", "stationery", 2900, 3500, 2),
    ("tee-loop", "Loop Tee", "Organic cotton, relaxed fit.", "apparel", 2200, 2800, 15),
    (
        "tote-canvas",
        "Canvas Tote",
        "Carries a week of shopping.",
        "apparel",
        1600,
        1600,
        20,
    ),
    ("cap-moss", "Moss Cap", "Washed twill.", "apparel", 1900, 2100, 1),
]


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        """A connection in autocommit mode, closed afterwards."""
        connection = sqlite3.connect(self.path, isolation_level=None)
        connection.row_factory = sqlite3.Row
        # SQLite only enforces foreign keys when each connection asks for it.
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        """All or nothing. IMMEDIATE takes the write lock first, so writers queue."""
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def prepare(self) -> None:
        """Create missing tables and add the demo data to an empty database."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(SCHEMA.read_text(encoding="utf-8"))
        with self.transaction() as connection:
            if connection.execute("SELECT 1 FROM customers LIMIT 1").fetchone():
                return
            connection.executemany(
                "INSERT INTO customers (id, name, email, role, staff_note)"
                " VALUES (?, ?, ?, ?, ?)",
                [(demo_id(key), *rest) for key, *rest in PEOPLE],
            )
            connection.executemany(
                "INSERT INTO products (id, sku, name, description, category,"
                " price_cents, list_price_cents, stock) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(demo_id(row[0]), *row) for row in PRODUCTS],
            )
