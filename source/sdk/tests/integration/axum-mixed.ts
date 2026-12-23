#!/usr/bin/env bun
/** One feature with four execution paths, including rollback in an extension. */
import { runPostgresFixture } from "./axum-postgres.ts";

await runPostgresFixture("axum-mixed", (sql) => {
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
});
