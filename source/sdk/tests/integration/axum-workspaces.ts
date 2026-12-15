#!/usr/bin/env bun
/** Plan and render the PostgreSQL migration, then exercise the generated repository and HTTP routes.
 * Run with bun source/sdk/tests/integration/axum-workspaces.ts with a running local Engine (DRYV_API_URL).
 */
import { runPostgresFixture } from "./axum-postgres.ts";

await runPostgresFixture("axum-workspaces");
