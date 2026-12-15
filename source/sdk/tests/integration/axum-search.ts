#!/usr/bin/env bun
/** Plan and render the PostgreSQL migration, then exercise the generated repository and HTTP routes.
 * Run with bun source/sdk/tests/integration/axum-search.ts with a running local Engine (DRYV_API_URL).
 */
import { runPostgresFixture } from "./axum-postgres.ts";

await runPostgresFixture("axum-search", (sql) => {
  const explain = sql(`EXPLAIN (ANALYZE, BUFFERS)
      SELECT id FROM catalog.items
      WHERE tenant = 'east' AND state = 'published' AND visible
        AND to_tsvector('simple'::regconfig, coalesce("displayName",'') || ' ' || coalesce("bodyText",''))
            @@ plainto_tsquery('simple'::regconfig,'quartz');`);
  console.log(explain);
  if (!explain.includes("dryv_idx_"))
    throw new Error("The generated text index was not used");
});
