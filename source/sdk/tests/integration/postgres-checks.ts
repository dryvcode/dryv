#!/usr/bin/env bun
/** Exercise generated constraints against a disposable database with a running local Engine. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { runPostgresFixture } from "./axum-postgres.ts";

await runPostgresFixture("postgres-checks", (sql, project) => {
  sql(readFileSync(join(project, "inserts.sql"), "utf8"));
  console.log(
    "PostgreSQL accepted valid boundaries and rejected invalid lengths, ranges, digests and enum arrays.",
  );
});
