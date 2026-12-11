import { createHash } from "node:crypto";
import type { StoredHook } from "./objects.runtime";
import type { QueryConnection } from "./persistence.types";
import { json, row, stable } from "./values.runtime";
import { compileRoutine, nativeValidationFunction } from "./routines.runtime";
export const nativeHookJobsSQL = `CREATE TABLE IF NOT EXISTS "_dryv"."hook_jobs"(id text PRIMARY KEY,plan jsonb NOT NULL,input jsonb NOT NULL,principal text,origin jsonb NOT NULL,status text NOT NULL DEFAULT 'pending',invalidations jsonb NOT NULL DEFAULT '[]'::jsonb,invalidated boolean NOT NULL DEFAULT FALSE)`;
const identifier = (value: string): string =>
  '"' + value.replaceAll('"', '""') + '"';
const text = (value: string): string =>
  "E'" + value.replaceAll("\\", "\\\\").replaceAll("'", "''") + "'";
function identity(hook: StoredHook): string {
  return (
    "dryv_" + createHash("sha256").update(hook.id).digest("hex").slice(0, 32)
  );
}
function table(hook: StoredHook): string {
  if (!hook.schema.table || !hook.schema.namespace)
    throw new Error("Native hooks require a named table and namespace");
  return (
    identifier(hook.schema.namespace) + "." + identifier(hook.schema.table)
  );
}
export function compileTrigger(hook: StoredHook, snake = true): string {
  const definition = hook.hook.definition,
    operation = hook.hook.operation,
    name = identity(hook),
    qualified = identifier(hook.schema.namespace!) + "." + identifier(name);
  if (definition.coverage !== "all-writes")
    throw new Error(
      "Native triggers cannot silently widen managed-write coverage",
    );
  if (
    operation.authenticated ||
    operation.policies.length ||
    operation.scope.length
  )
    throw new Error(
      "All-write triggers require explicit database authorization bindings",
    );
  const record = (value: "NEW" | "OLD"): string =>
    "jsonb_build_object(" +
    hook.schema.fields
      .flatMap((field) => [
        text(field.name),
        `to_jsonb(${value}.${identifier(snake ? field.column_snake : field.column)})`,
      ])
      .join(",") +
    ")";
  const input =
    "jsonb_build_object(" +
    Object.entries(definition.inputs)
      .flatMap(([key, binding]) => {
        let expression =
          binding.source === "change-id"
            ? "to_jsonb(gen_random_uuid()::text)"
            : record(binding.source === "current" ? "NEW" : "OLD");
        for (const part of binding.path)
          expression = `(${expression})->${text(part)}`;
        return [text(key), expression];
      })
      .join(",") +
    ")";
  const body =
    definition.timing === "after-commit"
      ? `INSERT INTO "_dryv"."hook_jobs"(id,plan,input,principal,origin) VALUES(gen_random_uuid()::text,${text(JSON.stringify(operation))}::jsonb,${input},NULL,'{}'::jsonb);`
      : `PERFORM ${qualified}_body(${input},'{"principal":null,"policies":{}}'::jsonb);`;
  const routine =
    definition.timing === "after-commit"
      ? ""
      : compileRoutine(
          {
            id: hook.id,
            namespace: hook.schema.namespace!,
            name: name + "_body",
            kind: "function",
            operation,
            dependencies: [],
          },
          snake,
        );
  const targetReturn = definition.event === "delete" ? "OLD" : "NEW";
  const delimiter =
    "$hook_" + createHash("sha256").update(body).digest("hex") + "$";
  // Keep helper identity separate from quoted function identifier.
  const actualBody = body.replace(
    `${qualified}_body`,
    `${identifier(hook.schema.namespace!)}.${identifier(name + "_body")}`,
  );
  return `${routine}\nCREATE OR REPLACE FUNCTION ${qualified}() RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog,pg_temp AS ${delimiter} BEGIN ${actualBody} RETURN ${targetReturn}; END ${delimiter};\nREVOKE ALL ON FUNCTION ${qualified}() FROM PUBLIC;\nCREATE TRIGGER ${identifier(name)} ${definition.timing === "before" ? "BEFORE" : "AFTER"} ${definition.event.toUpperCase()} ON ${table(hook)} FOR EACH ROW EXECUTE FUNCTION ${qualified}();`;
}
export async function reconcileTriggers(
  connection: QueryConnection,
  store: string,
  hooks: StoredHook[],
  allowDestructive = false,
  snake = true,
): Promise<void> {
  const selected = hooks.filter(
    (hook) => hook.hook.definition.coverage === "all-writes",
  );
  const compiled = selected.map((hook) => ({
    hook,
    ddl: compileTrigger(hook, snake),
  }));
  await connection.query(nativeValidationFunction);
  await connection.query(nativeHookJobsSQL);
  await connection.query(
    'CREATE TABLE IF NOT EXISTS "_dryv"."triggers"(store text NOT NULL,id text NOT NULL,evidence jsonb NOT NULL,PRIMARY KEY(store,id))',
  );
  const raw = json(
    await connection.query(
      'SELECT evidence FROM "_dryv"."triggers" WHERE store=$1 ORDER BY id FOR UPDATE',
      [store],
    ),
  );
  if (!Array.isArray(raw)) throw new Error("Invalid trigger observation");
  const old = raw.map((item) => row(row(item).evidence!));
  for (const prior of old) {
    const observed = json(
      await connection.query(
        "SELECT pg_get_triggerdef(t.oid,true) AS definition,pg_get_functiondef(t.tgfoid) AS body,n.nspname AS namespace,c.relname AS table_name,p.proname AS function_name FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_proc p ON p.oid=t.tgfoid WHERE t.tgrelid=$1::regclass AND t.tgname=$2",
        [prior.table, prior.name],
      ),
    );
    if (
      !Array.isArray(observed) ||
      observed.length !== 1 ||
      stable(row(observed[0]!)) !== prior.observed
    )
      throw new Error(`Database drift at trigger ${prior.id}`);
    const desired = compiled.find((item) => item.hook.id === prior.id);
    if (!desired || desired.ddl !== prior.desired) {
      if (!allowDestructive)
        throw new Error(
          `Trigger replacement/removal requires explicit intervention: ${prior.id}`,
        );
      await connection.query(
        `DROP TRIGGER ${identifier(String(prior.name))} ON ${identifier(String(row(observed[0]!).namespace))}.${identifier(String(row(observed[0]!).table_name))}`,
      );
      await connection.query(
        `DROP FUNCTION ${identifier(String(row(observed[0]!).namespace))}.${identifier(String(row(observed[0]!).function_name))}()`,
      );
      await connection.query(
        'DELETE FROM "_dryv"."triggers" WHERE store=$1 AND id=$2',
        [store, prior.id],
      );
    }
  }
  for (const { hook, ddl } of compiled) {
    if (old.some((item) => item.id === hook.id && item.desired === ddl))
      continue;
    const name = identity(hook),
      qualified = identifier(hook.schema.namespace!) + "." + identifier(name);
    const collision = json(
      await connection.query(
        "SELECT oid FROM pg_trigger WHERE tgrelid=$1::regclass AND tgname=$2",
        [table(hook), name],
      ),
    );
    if (!Array.isArray(collision) || collision.length)
      throw new Error("Unmanaged trigger collision");
    await connection.query(ddl);
    const observed = json(
      await connection.query(
        "SELECT pg_get_triggerdef(t.oid,true) AS definition,pg_get_functiondef(t.tgfoid) AS body,n.nspname AS namespace,c.relname AS table_name,p.proname AS function_name FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_proc p ON p.oid=t.tgfoid WHERE t.tgrelid=$1::regclass AND t.tgname=$2",
        [table(hook), name],
      ),
    );
    if (!Array.isArray(observed) || observed.length !== 1)
      throw new Error("Missing created trigger");
    await connection.query(
      'INSERT INTO "_dryv"."triggers"(store,id,evidence) VALUES($1,$2,$3::jsonb)',
      [
        store,
        hook.id,
        JSON.stringify({
          id: hook.id,
          name,
          table: table(hook),
          function: qualified,
          desired: ddl,
          observed: stable(row(observed[0]!)),
        }),
      ],
    );
  }
}

export interface HookAuthorization {
  resolve(
    principal: string | null,
    origin: import("./persistence.types").Row,
    operation: string,
  ): Promise<import("./persistence.types").TrustedContext>;
}
export interface HookEffects {
  persist(
    connection: QueryConnection,
    key: string,
    effects: import("./persistence.types").OperationEffect[],
  ): Promise<void>;
  invalidate(operation: string): Promise<void>;
}
/** The queue checkpoint and SQL effects commit together; authorization is always restored fresh. */
export class PostgresHookJobs {
  constructor(
    readonly runtime: import("./persistence.runtime").PersistenceRuntime,
    readonly connection: import("./persistence.types").TransactionConnection,
    readonly plans: ReadonlyMap<string, import("./persistence.types").Plan>,
    readonly authorization: HookAuthorization,
    readonly effects?: HookEffects,
  ) {}
  async drain(limit = 100): Promise<number> {
    let count = 0;
    for (let index = 0; index < limit; index++) {
      let selected: string | null = null;
      try {
        const completed = await this.connection.transaction(async (unit) => {
          const rows = json(
            await unit.query(
              `SELECT id,plan,input,principal,origin FROM "_dryv"."hook_jobs" WHERE status='pending' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1`,
            ),
          );
          if (!Array.isArray(rows) || !rows.length) return false;
          const job = row(rows[0]!);
          if (typeof job.id !== "string")
            throw new Error("Invalid hook job identity");
          selected = job.id;
          const definition = row(job.plan!);
          if (typeof definition.operation !== "string")
            throw new Error("Invalid pinned hook operation");
          const plan = this.plans.get(
            createHash("sha256").update(stable(definition)).digest("hex"),
          );
          if (!plan || plan.operation !== definition.operation)
            throw new Error("Pinned hook operation is unavailable");
          if (
            plan.required_runtime_features.some(
              (feature) =>
                !["events", "retry", "idempotency"].includes(feature),
            )
          )
            throw new Error(
              "Hook runtime feature requires an explicit adapter",
            );
          const context = await this.authorization.resolve(
            typeof job.principal === "string" ? job.principal : null,
            row(job.origin!),
            plan.operation,
          );
          const effects: import("./persistence.types").OperationEffect[] = [];
          const result = await this.runtime.executeInUnitOfWork(
            plan,
            job.input,
            context,
            unit,
            effects,
          );
          effects.push({
            operation: plan.operation,
            input: row(job.input!),
            result,
            invalidates: plan.invalidates,
          });
          if (
            effects.some((effect) => {
              const registered = [...this.plans.values()].find(
                (plan) => plan.operation === effect.operation,
              );
              return registered?.required_runtime_features.includes("events");
            }) &&
            !this.effects
          )
            throw new Error(
              "Emitted hook events require a transaction-aware outbox adapter",
            );
          if (this.effects) await this.effects.persist(unit, job.id, effects);
          const invalidations = [
            ...new Set(effects.flatMap((effect) => effect.invalidates)),
          ];
          await unit.query(
            `UPDATE "_dryv"."hook_jobs" SET status='completed',invalidations=$2::jsonb WHERE id=$1`,
            [job.id, JSON.stringify(invalidations)],
          );
          return true;
        });
        if (!completed) break;
        count++;
      } catch (error) {
        if (selected === null) throw error;
        await this.connection.query(
          `UPDATE "_dryv"."hook_jobs" SET status='parked' WHERE id=$1`,
          [selected],
        );
      }
    }
    if (this.effects) {
      const rows = json(
        await this.connection.query(
          `SELECT id,invalidations FROM "_dryv"."hook_jobs" WHERE status='completed' AND NOT invalidated ORDER BY id LIMIT $1`,
          [limit],
        ),
      );
      if (!Array.isArray(rows))
        throw new Error("Invalid hook invalidation evidence");
      for (const value of rows) {
        const item = row(value);
        if (!Array.isArray(item.invalidations))
          throw new Error("Invalid hook invalidation list");
        for (const operation of item.invalidations) {
          if (typeof operation !== "string")
            throw new Error("Invalid hook invalidation identity");
          await this.effects.invalidate(operation);
        }
        await this.connection.query(
          'UPDATE "_dryv"."hook_jobs" SET invalidated=TRUE WHERE id=$1',
          [item.id],
        );
      }
    }
    return count;
  }
  async retry(
    id: string,
    authorize: (identity: string) => Promise<boolean>,
  ): Promise<void> {
    if (!(await authorize(id)))
      throw new Error("Operator authorization required");
    await this.connection.query(
      `UPDATE "_dryv"."hook_jobs" SET status='pending' WHERE id=$1 AND status='parked'`,
      [id],
    );
  }
}
