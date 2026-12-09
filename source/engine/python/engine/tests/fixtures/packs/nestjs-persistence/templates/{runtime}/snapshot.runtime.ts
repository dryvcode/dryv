import type { DatabaseObjects } from "./objects.runtime";
import { viewQuery } from "./objects.runtime";
import { compileRoutine, nativeValidationFunction } from "./routines.runtime";
import { compileTrigger, nativeHookJobsSQL } from "./hooks.runtime";

export interface PostgresSnapshotOptions {
  /** Match the physical naming selected by the foundation SQL pack. */
  snake?: boolean;
}
const quote = (name: string): string => '"' + name.replaceAll('"', '""') + '"';
/** Initial snapshot SQL only. No connections, deployment ledger, workspace I/O or inferred fallback. */
export function compilePostgresObjects(
  objects: DatabaseObjects,
  options: PostgresSnapshotOptions = {},
): string {
  if (objects.backend !== "postgresql")
    throw new Error("PostgreSQL snapshot requires a PostgreSQL object plan");
  const snake = options.snake ?? false;
  const hooks = objects.hooks ?? [];
  if (hooks.some((hook) => hook.hook.definition.coverage !== "all-writes"))
    throw new Error(
      "Managed-write hooks execute in the application; native snapshot export requires explicit all-writes coverage",
    );
  const statements: string[] = [];
  if (objects.routines.length || hooks.length)
    statements.push(nativeValidationFunction);
  if (hooks.some((hook) => hook.hook.definition.timing === "after-commit"))
    statements.push(nativeHookJobsSQL);
  for (const routine of [...objects.routines].sort((a, b) =>
    a.id.localeCompare(b.id),
  )) {
    if (routine.provided) continue; // Project-owned body is supplied by the release assembler.
    statements.push(
      `CREATE SCHEMA IF NOT EXISTS ${quote(routine.namespace)};`,
      compileRoutine(routine, snake),
    );
  }
  for (const view of [...objects.views].sort((a, b) =>
    a.id.localeCompare(b.id),
  )) {
    statements.push(
      `CREATE SCHEMA IF NOT EXISTS ${quote(view.namespace)};`,
      `CREATE${view.materialized ? " MATERIALIZED" : ""} VIEW ${quote(view.namespace)}.${quote(view.name)} AS ${viewQuery(view, snake)};`,
    );
  }
  for (const hook of [...hooks].sort((a, b) => a.id.localeCompare(b.id)))
    statements.push(compileTrigger(hook, snake));
  return statements.join("\n") + (statements.length ? "\n" : "");
}
