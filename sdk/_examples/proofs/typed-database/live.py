"""Real SDK -> Axum -> generated repositories -> disposable PostgreSQL acceptance."""

from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import Awaitable
from uuid import UUID

import httpx
from dryv_client import CreateInput, DeleteInput, DryvClient, ListInput, UpdateInput
from dryv_client.errors import (
    ApiError,
    ReferenceConflictError,
    ReferenceInvalidError,
    ReferenceNotFoundError,
)
from dryv_client.operations.filesystem_create_folder import filesystem_create_folder
from dryv_client.operations.filesystem_delete_folder import filesystem_delete_folder
from dryv_client.operations.filesystem_list_folders import filesystem_list_folders
from dryv_client.operations.filesystem_soft_delete_folder import (
    filesystem_soft_delete_folder,
)
from dryv_client.operations.filesystem_update_folder import filesystem_update_folder
from dryv_client.operations.reference_list_schemes import reference_list_schemes
from dryv_client.operations.reference_list_values import (
    ListValuesInput,
    reference_list_values,
)
from dryv_client.operations.reference_lookup_value import (
    LookupValueInput,
    reference_lookup_value,
)

A = "00000000-0000-4000-8000-000000000001"
B = "00000000-0000-4000-8000-000000000002"


def sql(text: str) -> str:
    return subprocess.check_output(
        [
            "psql",
            os.environ["DATABASE_URL"],
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-Atc",
            text,
        ],
        text=True,
    ).strip()


def seed() -> None:
    # Setup/constraint probes are fixture SQL. Every application request below uses generated code.
    sql(f"""
    INSERT INTO reference.schemes (id, code, title, "tenantId") VALUES
      ('10000000-0000-4000-8000-000000000001','a%_','Literal prefix','{A}'),
      ('10000000-0000-4000-8000-000000000002','aX','Similar','{A}'),
      ('10000000-0000-4000-8000-000000000003','empty','Empty','{A}'),
      ('10000000-0000-4000-8000-000000000004','status','Status','{A}'),
      ('10000000-0000-4000-8000-000000000005','private','Other tenant','{B}');
    INSERT INTO reference.values (id, code, label, "schemeId", "tenantId") VALUES
      ('20000000-0000-4000-8000-000000000001','c2','Second','10000000-0000-4000-8000-000000000001','{A}'),
      ('20000000-0000-4000-8000-000000000002','c1','First','10000000-0000-4000-8000-000000000001','{A}'),
      ('20000000-0000-4000-8000-000000000003','x1','Other','10000000-0000-4000-8000-000000000001','{A}'),
      ('20000000-0000-4000-8000-000000000004','active','Active','10000000-0000-4000-8000-000000000004','{A}');
    ALTER TABLE filesystem.folders ADD CONSTRAINT fixture_check CHECK (code <> 'blocked');
    CREATE EXTENSION IF NOT EXISTS btree_gist;
    ALTER TABLE filesystem.folders ADD CONSTRAINT fixture_exclusion EXCLUDE USING gist (label WITH =) WHERE (label LIKE 'exclusive-%');
    CREATE FUNCTION filesystem.fixture_fault() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.code = 'backend-fault' THEN RAISE EXCEPTION 'private diagnostic' USING ERRCODE = 'XX000'; END IF; RETURN NEW; END $$;
    CREATE TRIGGER fixture_fault BEFORE INSERT ON filesystem.folders FOR EACH ROW EXECUTE FUNCTION filesystem.fixture_fault();
    """)


async def expect_error(
    awaitable: Awaitable[object], kind: type[ApiError], status: int
) -> ApiError:
    try:
        await awaitable
    except ApiError as error:
        assert isinstance(error, kind), (type(error), kind, error.payload)
        assert error.status == status, (error.status, error.payload)
        return error
    raise AssertionError("Expected a typed failure")


async def main() -> None:
    seed()
    async with (
        httpx.AsyncClient(headers={"x-test-principal": A}) as http,
        httpx.AsyncClient(headers={"x-test-principal": B}) as other_http,
        httpx.AsyncClient() as anonymous_http,
    ):
        client = DryvClient("http://127.0.0.1:8798", http)
        other = DryvClient(client.base_url, other_http)
        anonymous = DryvClient(client.base_url, anonymous_http)
        page = await reference_list_schemes(
            client, ListInput(limit=1, offset=0, child_prefix="c")
        )
        assert page.total == 4 and len(page.values) == 1
        assert [child.code for child in page.values[0].values] == ["c1", "c2", "x1"]
        assert page.values[0].count == 3 and page.values[0].filtered_count == 2
        roots = [
            row.code
            for offset in range(4)
            for row in (
                await reference_list_schemes(client, ListInput(limit=1, offset=offset))
            ).values
        ]
        assert roots == ["a%_", "aX", "empty", "status"]
        empty = await reference_list_schemes(
            client, ListInput(prefix="empty", limit=2, offset=0)
        )
        assert empty.values[0].values == [] and empty.values[0].count == 0
        literal = await reference_list_schemes(
            client, ListInput(prefix="a%_", limit=999, offset=-2)
        )
        assert literal.total == 1 and literal.limit == 200 and literal.offset == 0
        scoped = await reference_list_schemes(other, ListInput(limit=5, offset=0))
        assert [row.code for row in scoped.values] == ["private"]
        await expect_error(
            reference_list_schemes(anonymous, ListInput(limit=1, offset=0)),
            ApiError,
            403,
        )
        lookup = await reference_lookup_value(
            client, LookupValueInput(scheme_code="status", value_code="active")
        )
        assert lookup.scheme.code == "status" and lookup.label == "Active"
        values = await reference_list_values(
            client,
            ListValuesInput(scheme_id=UUID("10000000-0000-4000-8000-000000000001")),
        )
        assert [row.code for row in values] == ["c1", "c2", "x1"]
        await expect_error(
            reference_lookup_value(
                client, LookupValueInput(scheme_code="status", value_code="missing")
            ),
            ReferenceNotFoundError,
            404,
        )
        parent = await filesystem_create_folder(
            client, CreateInput(code="parent", label="Parent")
        )
        child = await filesystem_create_folder(
            client, CreateInput(code="child", label="Child", parent_id=parent.id)
        )
        assert (
            sql(f"SELECT count(*) FROM filesystem.folders WHERE id='{parent.id}'")
            == "1"
        )
        visible = await filesystem_list_folders(client)
        assert any(row.parent is None for row in visible)
        assert (
            next(row for row in visible if row.id == child.id).parent.code == "parent"
        )
        preserved = await filesystem_update_folder(client, UpdateInput(id=child.id))
        assert preserved.label == "Child" and preserved.parent_id == parent.id
        cleared = await filesystem_update_folder(
            client, UpdateInput(id=child.id, label=None)
        )
        assert cleared.label is None and cleared.parent_id == parent.id
        await expect_error(
            filesystem_update_folder(other, UpdateInput(id=child.id, code="stolen")),
            ReferenceNotFoundError,
            404,
        )
        await expect_error(
            filesystem_create_folder(client, CreateInput(code="parent")),
            ReferenceConflictError,
            409,
        )
        await expect_error(
            filesystem_create_folder(
                client, CreateInput(code="bad-fk", parent_id=UUID(B))
            ),
            ReferenceInvalidError,
            422,
        )
        await expect_error(
            filesystem_create_folder(client, CreateInput()), ReferenceInvalidError, 422
        )
        await expect_error(
            filesystem_create_folder(client, CreateInput(code="blocked")),
            ReferenceInvalidError,
            422,
        )
        await expect_error(
            filesystem_update_folder(
                client, UpdateInput(id=parent.id, code="blocked", label="Rolled back")
            ),
            ReferenceInvalidError,
            422,
        )
        assert (
            sql(f"SELECT label FROM filesystem.folders WHERE id='{parent.id}'")
            == "Parent"
        )
        await filesystem_create_folder(
            client, CreateInput(code="exclusive-1", label="exclusive-label")
        )
        await expect_error(
            filesystem_create_folder(
                client, CreateInput(code="exclusive-2", label="exclusive-label")
            ),
            ReferenceConflictError,
            409,
        )
        await expect_error(
            filesystem_delete_folder(client, DeleteInput(id=parent.id)),
            ReferenceConflictError,
            409,
        )
        invalid = await http.post(client.base_url + "/folders", json={"code": None})
        assert (
            invalid.status_code == 422 and invalid.json()["issues"][0]["path"] == "code"
        )
        invalid = await http.post(client.base_url + "/folders", json={"code": ""})
        assert (
            invalid.status_code == 422 and invalid.json()["code"] == "invalid_reference"
        )
        await expect_error(
            filesystem_create_folder(client, CreateInput(code="operation-denied")),
            ApiError,
            403,
        )
        invalid = await http.post(
            client.base_url + "/folders",
            json={"code": "invalid-label", "label": "forbidden-label"},
        )
        assert (
            invalid.status_code == 422 and invalid.json()["code"] == "validation_error"
        )
        await expect_error(
            filesystem_create_folder(client, CreateInput(code="backend-fault")),
            ApiError,
            500,
        )
        assert (
            sql(
                "SELECT count(*) FROM filesystem.folders WHERE code IN ('bad-fk','blocked','exclusive-2','backend-fault')"
            )
            == "0"
        )
        deleted = await filesystem_soft_delete_folder(client, DeleteInput(id=child.id))
        assert deleted.deleted_at is not None
        assert child.id not in [row.id for row in await filesystem_list_folders(client)]
        assert (
            sql(f"SELECT count(*) FROM filesystem.folders WHERE id='{child.id}'") == "1"
        )
        await filesystem_delete_folder(client, DeleteInput(id=child.id))
        await filesystem_delete_folder(client, DeleteInput(id=parent.id))
        assert (
            sql(
                f"SELECT count(*) FROM filesystem.folders WHERE id IN ('{child.id}','{parent.id}')"
            )
            == "0"
        )
        print(
            "LIVE PASS: generated joins, collections, counts, literal prefix, stable paging, trusted scope, CRUD, omission/null, rollback, soft delete and SQLSTATE errors"
        )


if __name__ == "__main__":
    asyncio.run(main())
