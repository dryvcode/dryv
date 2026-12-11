"""Each test gets its own freshly seeded database and the real application."""

import os
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Importing app.main builds the default application; keep it away from data/.
os.environ.setdefault("STORE_DATABASE", str(Path(tempfile.mkdtemp()) / "import.db"))

from app.database import demo_id
from app.main import create_app

ADA = {"Authorization": "Bearer demo-ada"}
GRACE = {"Authorization": "Bearer demo-grace"}
STAFF = {"Authorization": "Bearer demo-staff"}


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "store.db"


@pytest.fixture
def client(database_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(database_path)) as test_client:
        yield test_client


@pytest.fixture
def stock(client: TestClient) -> Callable[[str], int]:
    """The units left of a seeded product, by SKU."""

    def read(sku: str) -> int:
        response = client.get(f"/shop/catalog/products/{demo_id(sku)}")
        return int(response.json()["stock"])

    return read
