import { createHash } from "node:crypto";
import type {
  Plan,
  TransactionConnection,
  Json,
  Row,
} from "./persistence.types";
import { Sql } from "./persistence.runtime";
import { json, row, stable } from "./values.runtime";
export interface StoredView {
  id: string;
  namespace: string;
  name: string;
  materialized: boolean;
  read: Plan;
  dependencies: string[];
}
export interface StoredRoutine {
  provided?: boolean;
  id: string;
  namespace: string;
  name: string;
  kind: "function" | "procedure";
  operation: Plan;
  dependencies: string[];
}
export interface StoredHook {
  id: string;
  schema: import("./persistence.types").Schema;
  hook: import("./persistence.types").HookPlan;
}
export interface CollectionDefinition {
  id: string;
  name: string;
  schema: import("./persistence.types").Schema;
  primary_key: string[];
  indexes: { name: string; fields: string[]; unique: boolean }[];
}
export interface DatabaseObjects {
  store: string;
  backend: string;
  views: StoredView[];
  routines: StoredRoutine[];
  hooks?: StoredHook[];
  collections?: CollectionDefinition[];
  implementations?: { operation: string; module: string; symbol: string }[];
}
const quote = (name: string): string => '"' + name.replaceAll('"', '""') + '"';
const physical = (view: { namespace: string; name: string }): string =>
  quote(view.namespace) + "." + quote(view.name);
/** SQL syntax only: all read semantics and relationship paths are Engine plans. */
export function viewQuery(view: StoredView, snake = true): string {
  const plan = view.read,
    read = plan.read;
  if (
    !read ||
    read.parameters.length ||
    read.page ||
    plan.scope.length ||
    plan.authenticated ||
    plan.policies.length
  )
    throw new Error("Stored view requires a parameterless context-free read");
  const sql = new Sql(plan, {}, snake),
    alias = sql.alias();
  const shape = sql.shape(read.root, alias, read.select);
  const fields = read.select.map((item) => quote(item.name));
  const where = [
    ...sql.predicates(read.root, alias, read.where),
    ...sql.rules(read.root, alias, read.rules ?? []),
  ];
  if (sql.values.length)
    throw new Error("Stored view cannot capture runtime query parameters");
  // JSON reconstruction preserves nested schema shapes while direct columns keep their native SQL type.
  const select = read.select.map((item, index) =>
    item.kind === "field" && item.column
      ? `${sql.column(read.root, alias, item.column)} AS ${fields[index]}`
      : `(${shape})->${"'" + item.name.replaceAll("'", "''") + "'"} AS ${fields[index]}`,
  );
  return `SELECT ${select.join(",")} FROM ${sql.table(read.root)} ${alias}${where.length ? " WHERE " + where.join(" AND ") : ""}`;
}
interface ManagedView {
  id: string;
  namespace: string;
  name: string;
  materialized: boolean;
  definition: string;
  desired: string;
}
function decode(value: Json): ManagedView {
  const item = row(value);
  for (const key of ["id", "namespace", "name", "definition", "desired"])
    if (typeof item[key] !== "string")
      throw new Error("Invalid managed view evidence");
  if (typeof item.materialized !== "boolean")
    throw new Error("Invalid materialization evidence");
  return {
    id: String(item.id),
    namespace: String(item.namespace),
    name: String(item.name),
    materialized: item.materialized,
    definition: String(item.definition),
    desired: String(item.desired),
  };
}
export class PostgresDatabaseObjects {
  constructor(
    readonly connection: TransactionConnection,
    readonly store: string,
    readonly snake = true,
  ) {}
  async reconcile(
    plan: DatabaseObjects,
    allowDestructive = false,
  ): Promise<void> {
    if (plan.backend !== "postgresql" || plan.store !== this.store)
      throw new Error("Database object target mismatch");

    await this.connection.transaction(async (unit) => {
      await unit.query("SELECT pg_advisory_xact_lock(hashtextextended($1,0))", [
        "dryv:objects:" + this.store,
      ]);
      const { reconcileRoutines } = await import("./routines.runtime");
      const { reconcileTriggers } = await import("./hooks.runtime");
      await reconcileTriggers(
        unit,
        this.store,
        plan.hooks ?? [],
        allowDestructive,
        this.snake,
      );
      await reconcileRoutines(
        unit,
        this.store,
        plan.routines,
        allowDestructive,
      );
      await unit.query('CREATE SCHEMA IF NOT EXISTS "_dryv"');
      await unit.query(
        `CREATE TABLE IF NOT EXISTS "_dryv"."hook_jobs"(id text PRIMARY KEY,plan jsonb NOT NULL,input jsonb NOT NULL,principal text,origin jsonb NOT NULL,status text NOT NULL DEFAULT 'pending',invalidations jsonb NOT NULL DEFAULT '[]'::jsonb,invalidated boolean NOT NULL DEFAULT FALSE)`,
      );
      await unit.query(
        'CREATE TABLE IF NOT EXISTS "_dryv"."objects" (store text NOT NULL,id text NOT NULL,evidence jsonb NOT NULL,PRIMARY KEY(store,id))',
      );
      const evidence = json(
        await unit.query(
          'SELECT evidence FROM "_dryv"."objects" WHERE store=$1 ORDER BY id FOR UPDATE',
          [this.store],
        ),
      );
      if (!Array.isArray(evidence))
        throw new Error("Invalid object observation");
      const old = new Map(
        evidence.map((item) => {
          const entry = decode(row(item).evidence!);
          return [entry.id, entry];
        }),
      );
      const desired = new Set(plan.views.map((view) => view.id));
      for (const [id, view] of old) {
        const observation = json(
          await unit.query(
            "SELECT pg_get_viewdef(c.oid,true) AS definition,c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=$1 AND c.relname=$2",
            [view.namespace, view.name],
          ),
        );
        if (
          !Array.isArray(observation) ||
          observation.length !== 1 ||
          row(observation[0]!).definition !== view.definition ||
          row(observation[0]!).relkind !== (view.materialized ? "m" : "v")
        )
          throw new Error(`Database drift at ${id}`);
        if (!desired.has(id)) {
          if (!allowDestructive)
            throw new Error(`Removal requires explicit intervention: ${id}`);
          await unit.query(
            `DROP ${view.materialized ? "MATERIALIZED " : ""}VIEW ${physical(view)}`,
          );
          await unit.query(
            'DELETE FROM "_dryv"."objects" WHERE store=$1 AND id=$2',
            [this.store, id],
          );
        }
      }
      for (const view of plan.views) {
        const query = viewQuery(view, this.snake),
          digest = createHash("sha256")
            .update(stable(json(view)))
            .digest("hex"),
          prior = old.get(view.id);
        if (prior?.desired === digest) continue;
        if (prior) {
          if (!allowDestructive)
            throw new Error(
              `Replacement requires explicit intervention: ${view.id}`,
            );
          await unit.query(
            `DROP ${prior.materialized ? "MATERIALIZED " : ""}VIEW ${physical(prior)}`,
          );
        } else {
          const collision = json(
            await unit.query(
              "SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=$1 AND c.relname=$2",
              [view.namespace, view.name],
            ),
          );
          if (!Array.isArray(collision) || collision.length)
            throw new Error(`Unmanaged object collision at ${view.id}`);
        }
        await unit.query(
          `CREATE SCHEMA IF NOT EXISTS ${quote(view.namespace)}`,
        );
        await unit.query(
          `CREATE ${view.materialized ? "MATERIALIZED " : ""}VIEW ${physical(view)} AS ${query}`,
        );
        const observed = json(
          await unit.query(
            "SELECT pg_get_viewdef($1::regclass,true) AS definition",
            [physical(view)],
          ),
        );
        if (
          !Array.isArray(observed) ||
          typeof row(observed[0]!).definition !== "string"
        )
          throw new Error("Missing created view");
        const record: ManagedView = {
          id: view.id,
          namespace: view.namespace,
          name: view.name,
          materialized: view.materialized,
          definition: String(row(observed[0]!).definition),
          desired: digest,
        };
        await unit.query(
          'INSERT INTO "_dryv"."objects"(store,id,evidence) VALUES($1,$2,$3::jsonb) ON CONFLICT(store,id) DO UPDATE SET evidence=excluded.evidence',
          [this.store, view.id, JSON.stringify(record)],
        );
      }
    });
  }
  async drainInvalidations(
    invalidate: (operation: string) => Promise<void>,
    limit = 100,
  ): Promise<number> {
    return this.connection.transaction(async (unit) => {
      const rows = json(
        await unit.query(
          'SELECT id::text AS id,operation FROM "_dryv"."invalidations" ORDER BY id FOR UPDATE SKIP LOCKED LIMIT $1',
          [limit],
        ),
      );
      if (!Array.isArray(rows)) throw new Error("Invalid invalidation queue");
      for (const value of rows) {
        const item = row(value);
        if (typeof item.operation !== "string" || typeof item.id !== "string")
          throw new Error("Invalid committed invalidation");
        await invalidate(item.operation);
        await unit.query('DELETE FROM "_dryv"."invalidations" WHERE id=$1', [
          item.id,
        ]);
      }
      return rows.length;
    });
  }
  async refresh(view: StoredView): Promise<void> {
    if (!view.materialized) throw new Error("Refresh requires materialization");
    await this.connection.query(`REFRESH MATERIALIZED VIEW ${physical(view)}`);
  }
}
