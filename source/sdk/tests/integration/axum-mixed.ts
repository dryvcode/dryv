#!/usr/bin/env bun
/** One feature with four execution paths, including rollback in an extension. */
import { strict as assert } from "node:assert";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { evolution } from "./postgres-evolution.ts";
import { runPostgresFixture } from "./axum-postgres.ts";

await runPostgresFixture(
  "axum-mixed",
  async (sql, project, container, connection) => {
    // Four parents, six reductions and a one-row lookup. Count every SELECT
    // against the fixture tables, even when the same statement runs twice.
    const report = sql(`DO $$
    DECLARE requests bigint; transferred bigint; overread boolean;
    BEGIN
      SELECT sum(calls), sum(rows), bool_or(query LIKE '%"notes"%')
        INTO requests, transferred, overread
        FROM pg_stat_statements
        WHERE query LIKE 'SELECT %' AND query LIKE '%"shelf".%';
      IF requests IS NULL OR requests > 8 OR transferred > 4 + 4 * 6 + 1 OR overread THEN
        RAISE EXCEPTION 'Unexpected read cost: % queries, % rows, notes selected %',
          requests, transferred, overread;
      END IF;
    END $$;
    SELECT sum(calls) AS queries, sum(rows) AS transferred FROM pg_stat_statements
      WHERE query LIKE 'SELECT %' AND query LIKE '%"shelf".%';`);
    console.log(report);

    // An uncached repository route must retain its generated policy evaluator.
    const cwd = join(project, "app");
    mkdirSync(join(cwd, "src/bin"), { recursive: true });
    writeFileSync(
      join(cwd, "src/bin/bypass.rs"),
      `use std::sync::Arc;
use shelf_api::{routers::{build_shelf_library_router, ShelfLibraryService}, security::Guard};
fn replace(service: Arc<dyn ShelfLibraryService>, guard: Arc<dyn Guard>) {
    let _ = build_shelf_library_router(service, guard);
}
fn main() {}
`,
    );
    const check = Bun.spawnSync(["cargo", "check", "--bin", "bypass"], { cwd });
    const errors = check.stderr.toString();
    assert.notEqual(check.exitCode, 0);
    assert.match(errors, /E0308/);
    assert.match(errors, /expected .*DatabaseService/);
    assert.match(errors, /found .*ShelfLibraryService/);
    await evolution(project, container, connection);
  },
);
