import { createHash, randomUUID } from "node:crypto";
import type {
  CacheStore,
  CustomOperationHandler,
  OperationEffect,
  Check,
  Column,
  Failure,
  Field,
  Json,
  Order,
  Plan,
  PersistenceDurability,
  Predicate,
  QueryConnection,
  Row,
  Rule,
  Selection,
  Source,
  Step,
  TransactionConnection,
  TrustedContext,
} from "./persistence.types";

export abstract class PersistencePolicyResolver {
  abstract resolve(operation: string): Promise<TrustedContext>;
}

export function transactionConflict(error: unknown): boolean {
  return (
    error !== null &&
    typeof error === "object" &&
    "code" in error &&
    (error.code === "40001" || error.code === "40P01")
  );
}

export { PersistenceFailure, json, evaluate } from "./values.runtime";
import {
  PersistenceFailure,
  json,
  evaluate,
  row,
  source,
  checks,
  changeInput,
  validate,
  stable,
  equal,
  invalid,
  deny,
} from "./values.runtime";
const identifier = (name: string): string => `"${name.replaceAll('"', '""')}"`;
const literal = (name: string): string => `'${name.replaceAll("'", "''")}'`;
export class Sql {
  readonly values: Json[] = [];
  private sequence = 0;
  constructor(
    readonly plan: Plan,
    readonly parameters: Row,
    readonly snake: boolean,
  ) {}
  bind(value: Json): string {
    this.values.push(value);
    return `$${this.values.length}`;
  }
  alias(): string {
    return `r${this.sequence++}`;
  }
  schema(id: string) {
    const schema = this.plan.schemas.find((item) => item.id === id);
    if (!schema || !schema.table)
      throw new Error(`Missing stored schema ${id}`);
    return schema;
  }
  table(id: string): string {
    const schema = this.schema(id);
    return [schema.namespace, schema.table]
      .filter((value): value is string => value !== null)
      .map(identifier)
      .join(".");
  }
  field(id: string, name: string, alias: string): string {
    const field = this.schema(id).fields.find((item) => item.name === name);
    if (!field) throw new Error(`Missing field ${id}/${name}`);
    return `${alias}.${identifier(this.snake ? field.column_snake : field.column)}`;
  }
  path(
    root: string,
    alias: string,
    path: Step[],
  ): { root: string; alias: string; from: string; where: string } {
    let from = "",
      where = "",
      current = root,
      previous = alias;
    for (const step of path) {
      if (step.source !== current)
        throw new Error("Discontinuous canonical path");
      const next = this.alias();
      const condition = [
        { source_field: step.source_field, target_field: step.target_field },
        ...step.matches,
      ]
        .map(
          (pair) =>
            `${this.field(step.target, pair.target_field, next)} = ${this.field(current, pair.source_field, previous)}`,
        )
        .join(" AND ");
      if (!from) {
        from = `${this.table(step.target)} ${next}`;
        where = condition;
      } else from += ` JOIN ${this.table(step.target)} ${next} ON ${condition}`;
      current = step.target;
      previous = next;
    }
    return { root: current, alias: previous, from, where };
  }
  column(root: string, alias: string, column: Column): string {
    if (!column.path.length) {
      const field = this.schema(root).fields.find(
        (item) => item.name === column.field,
      );
      const expression = this.field(root, column.field, alias);
      if (field?.scalar === "geometry") {
        if (field.geometry?.srid !== 4326)
          throw new Error(
            "This pack requires an explicit geometry adapter outside SRID 4326",
          );
        return `ST_AsGeoJSON(${expression})::jsonb`;
      }
      return expression;
    }
    const target = this.path(root, alias, column.path);
    return `(SELECT ${this.column(target.root, target.alias, { field: column.field, path: [] })} FROM ${target.from} WHERE ${target.where})`;
  }
  predicates(root: string, alias: string, items: Predicate[]): string[] {
    const operators: { [key: string]: string } = {
      equal: "IS NOT DISTINCT FROM",
      "less-than": "<",
      "less-than-or-equal": "<=",
      "greater-than": ">",
      "greater-than-or-equal": ">=",
    };
    return items.flatMap((item) => {
      const column = this.column(root, alias, item.column);
      if (item.operator === "null")
        return [`${column} IS ${item.is_null ? "" : "NOT "}NULL`];
      const value =
        item.parameter == null ? undefined : this.parameters[item.parameter];
      if (value === undefined) return [];
      if (item.operator === "starts-with")
        return [
          `${column} LIKE ${this.bind(String(value).replace(/[\\%_]/g, "\\$&") + "%")} ESCAPE E'\\\\'`,
        ];
      const operator = operators[item.operator];
      if (!operator) throw new Error(`Unsupported predicate ${item.operator}`);
      return [`${column} ${operator} ${this.bind(value)}`];
    });
  }
  ordering(root: string, alias: string, order: Order[]): string {
    return order.length
      ? " ORDER BY " +
          order
            .map(
              (item) =>
                `${this.column(root, alias, item.column)} ${item.direction === "desc" ? "DESC" : "ASC"}`,
            )
            .join(",")
      : "";
  }
  expression(rule: Rule, root: string, alias: string): string {
    if (rule.kind === "literal")
      return literal(JSON.stringify(rule.value)) + "::jsonb";
    if (rule.kind === "now") return "to_jsonb(transaction_timestamp())";
    if (rule.kind === "context") {
      if (!["schema", "record"].includes(rule.context) || !rule.path.length)
        throw new Error("SQL query expressions require local record fields");
      return rule.path
        .slice(1)
        .reduce(
          (value, key) => `(${value})->${literal(key)}`,
          `to_jsonb(${this.field(root, rule.path[0]!, alias)})`,
        );
    }
    const args = rule.children.map((child) =>
      this.expression(child, root, alias),
    );
    if (rule.kind === "not")
      return `to_jsonb(NOT COALESCE((${args[0]} #>> '{}')::boolean,FALSE))`;
    if (rule.kind === "logical")
      return `to_jsonb(${args.map((value) => `COALESCE((${value} #>> '{}')::boolean,FALSE)`).join(rule.operator === "and" ? " AND " : " OR ")})`;
    const operators: { [key: string]: string } = {
      equal: "IS NOT DISTINCT FROM",
      "not-equal": "IS DISTINCT FROM",
      "less-than": "<",
      "less-than-or-equal": "<=",
      "greater-than": ">",
      "greater-than-or-equal": ">=",
      add: "+",
      subtract: "-",
      multiply: "*",
      divide: "/",
    };
    const operator = operators[rule.operator];
    if (!operator) throw new Error("Unsupported SQL query expression");
    if (rule.kind === "arithmetic")
      return `to_jsonb(${args.map((value) => `(${value} #>> '{}')::numeric`).join(operator)})`;
    if (rule.operator === "equal" || rule.operator === "not-equal")
      return `to_jsonb(COALESCE(${args[0]},'null'::jsonb) ${operator} COALESCE(${args[1]},'null'::jsonb))`;
    return `to_jsonb(COALESCE(${args[0]} IS NOT NULL AND ${args[1]} IS NOT NULL AND ${args[0]}<>'null'::jsonb AND ${args[1]}<>'null'::jsonb AND jsonb_typeof(${args[0]})=jsonb_typeof(${args[1]}) AND ${args[0]} ${operator} ${args[1]},FALSE))`;
  }
  rules(root: string, alias: string, items: Rule[]): string[] {
    return items.map(
      (rule) =>
        `COALESCE((${this.expression(rule, root, alias)} #>> '{}')::boolean,FALSE)`,
    );
  }
  shape(root: string, alias: string, selections: Selection[]): string {
    return (
      "jsonb_build_object(" +
      selections
        .flatMap((item) => {
          let expression: string;
          if (item.kind === "expression") {
            if (!item.rule) throw new Error("Missing query expression");
            expression = this.expression(item.rule, root, alias);
          } else if (item.kind === "field") {
            if (!item.column) throw new Error("Missing selected column");
            expression = this.column(root, alias, item.column);
          } else {
            const target = this.path(root, alias, item.path);
            const where =
              [
                target.where,
                ...this.predicates(target.root, target.alias, item.where),
              ]
                .filter(Boolean)
                .join(" AND ") || "TRUE";
            if (item.kind === "count")
              expression = `(SELECT count(*) FROM ${target.from} WHERE ${where})`;
            else {
              const selection = this.shape(
                target.root,
                target.alias,
                item.select,
              );
              const query = `SELECT ${selection} AS value FROM ${target.from} WHERE ${where}${this.ordering(target.root, target.alias, item.order)}`;
              expression = item.path.some((step) => step.many)
                ? `(SELECT COALESCE(jsonb_agg(n.value),'[]'::jsonb) FROM (${query}) n)`
                : `(${query})`;
            }
          }
          return [literal(item.name), expression];
        })
        .join(",") +
      ")"
    );
  }
}
async function rows(
  connection: QueryConnection,
  sql: string,
  values: Json[],
): Promise<Row[]> {
  const result = json(await connection.query(sql, values));
  if (!Array.isArray(result)) throw new Error("Database did not return rows");
  return result.map(row);
}
/** One instance per selected logical store. Connection resolution belongs to application DI. */
export class StoreConnections {
  constructor(readonly stores: ReadonlyMap<string, TransactionConnection>) {}
  resolve(store: string | null | undefined): TransactionConnection {
    if (store == null)
      throw new Error(
        "A named store connection requires canonical store ownership",
      );
    const connection = this.stores.get(store);
    if (!connection)
      throw new Error(`No explicitly configured connection for store ${store}`);
    return connection;
  }
}

export class PersistenceRuntime {
  constructor(
    readonly connection: TransactionConnection | StoreConnections,
    readonly cache?: CacheStore,
    readonly snake = true,
    readonly durability?: PersistenceDurability,
    readonly custom: ReadonlyMap<string, CustomOperationHandler> = new Map(),
  ) {}
  async execute(
    plan: Plan,
    value: unknown,
    context: TrustedContext,
  ): Promise<Json> {
    if (
      plan.required_runtime_features.some(
        (feature) =>
          !this.durability ||
          !["events", "retry", "idempotency"].includes(feature),
      )
    )
      throw new Error(
        `This pack requires an explicit runtime adapter for: ${plan.required_runtime_features.join(", ")}`,
      );
    const connection =
      this.connection instanceof StoreConnections
        ? this.connection.resolve(plan.store)
        : plan.store == null
          ? this.connection
          : (() => {
              throw new Error(
                "Use StoreConnections for canonical named stores",
              );
            })();
    const input = row(json(value));
    if (plan.authenticated && !context.principal) deny();
    for (const policy of plan.policies)
      if (!context.policies.has(policy)) deny();
    for (const field of plan.input_fields) validate(field, input[field.name]);
    for (const name of Object.keys(input))
      if (!plan.input_fields.some((field) => field.name === name))
        invalid(`Unknown input ${name}`);
    checks(plan.checks, input, {});
    let cacheKey: string | undefined;
    if (plan.read && plan.cache_seconds && this.cache) {
      const policies: Row = Object.create(null);
      for (const [key, values] of context.policies)
        policies[key] = { ...values };
      cacheKey = `dryv:${plan.operation}:${await this.cache.version(plan.operation)}:${createHash(
        "sha256",
      )
        .update(
          stable({
            input,
            principal: context.principal,
            policies,
            store: plan.store ?? null,
          }),
        )
        .digest("hex")}`;
      const cached = await this.cache.get(cacheKey);
      if (cached !== null) return json(JSON.parse(cached));
    }
    let result: Json;
    const effects: OperationEffect[] = [];
    try {
      result =
        this.durability &&
        (plan.write ||
          plan.custom ||
          plan.atomic ||
          plan.required_runtime_features.length)
          ? await this.durability.execute(
              plan,
              input,
              context,
              (manager) => this.run(manager, plan, input, context, effects),
              effects,
            )
          : plan.write || plan.transaction || plan.atomic
            ? await this.transaction(connection, plan, input, context, effects)
            : await this.run(connection, plan, input, context);
    } catch (error) {
      this.failure(plan, error);
    }
    // Awaiting transaction() above proves commit; rollback never reaches invalidation.
    if (
      (plan.write || plan.custom || plan.atomic) &&
      this.cache &&
      !this.durability
    )
      for (const operation of new Set([
        ...plan.invalidates,
        ...effects.flatMap((item) => item.invalidates),
      ]))
        await this.cache.invalidate(operation);
    if (cacheKey && plan.cache_seconds && this.cache)
      await this.cache.set(
        cacheKey,
        JSON.stringify(result),
        plan.cache_seconds,
      );
    return result;
  }
  private async transaction(
    connection: TransactionConnection,
    plan: Plan,
    input: Row,
    context: TrustedContext,
    effects: OperationEffect[],
  ): Promise<Json> {
    const attempts = plan.atomic ? (plan.retry_attempts ?? 1) : 1;
    for (let attempt = 0; ; attempt++) {
      effects.length = 0;
      try {
        return await connection.transaction(
          (manager) => this.run(manager, plan, input, context, effects),
          {
            isolation: plan.atomic?.isolation,
            readOnly: plan.atomic?.read_only,
            timeoutSeconds: plan.timeout_seconds,
          },
        );
      } catch (error) {
        if (!transactionConflict(error) || attempt + 1 >= attempts) throw error;
        await new Promise((resolve) =>
          setTimeout(resolve, (plan.retry_backoff ?? 0) * 1000),
        );
      }
    }
  }
  private failure(plan: Plan, error: unknown): never {
    if (error instanceof PersistenceFailure) throw error;
    if (typeof error === "object" && error !== null && "code" in error) {
      const code = error.code;
      const kinds: { [key: string]: string } = {
        "23502": "not-null",
        "23503": plan.write?.kind === "delete" ? "referenced" : "foreign-key",
        "23505": "unique",
        "23514": "check",
        "23P01": "exclusion",
      };
      const constraint = "constraint" in error ? error.constraint : undefined;
      const column = "column" in error ? error.column : undefined;
      const binding = plan.failures.find(
        (item) =>
          item.kind === kinds[String(code)] &&
          (!item.constraint || item.constraint === constraint) &&
          (!item.field ||
            plan.schemas
              .flatMap((schema) => schema.fields)
              .some(
                (field) =>
                  field.name === item.field &&
                  (this.snake ? field.column_snake : field.column) === column,
              )),
      );
      if (binding)
        throw new PersistenceFailure(binding.failure, String(code), error);
    }
    throw error;
  }
  /** Called only inside the durable adapter's selected-store transaction. */
  async executeInUnitOfWork(
    plan: Plan,
    value: unknown,
    context: TrustedContext,
    connection: QueryConnection,
    effects: OperationEffect[] = [],
  ): Promise<Json> {
    const input = row(json(value));
    if (plan.authenticated && !context.principal) deny();
    for (const policy of plan.policies)
      if (!context.policies.has(policy)) deny();
    for (const field of plan.input_fields) validate(field, input[field.name]);
    for (const name of Object.keys(input))
      if (!plan.input_fields.some((field) => field.name === name))
        invalid(`Unknown input ${name}`);
    checks(plan.checks, input, {});
    try {
      return await this.run(connection, plan, input, context, effects);
    } catch (error) {
      return this.failure(plan, error);
    }
  }
  private async run(
    connection: QueryConnection,
    plan: Plan,
    input: Row,
    context: TrustedContext,
    effects: OperationEffect[] = [],
  ): Promise<Json> {
    if (plan.native) {
      const name =
        identifier(plan.native.namespace) + "." + identifier(plan.native.name);
      const trusted = {
        principal: context.principal,
        policies: Object.fromEntries(context.policies),
      };
      const result = await rows(
        connection,
        plan.native.kind === "function"
          ? `SELECT ${name}($1::jsonb,$2::jsonb) AS value`
          : `CALL ${name}($1::jsonb,$2::jsonb,NULL)`,
        [JSON.stringify(input), JSON.stringify(trusted)],
      );
      return (
        result[0]?.[plan.native.kind === "function" ? "value" : "p_result"] ??
        null
      );
    }
    if (plan.custom) {
      const handler = this.custom.get(plan.operation);
      if (!handler)
        throw new Error(`Missing custom implementation ${plan.operation}`);
      const { validate } = await import("./transaction.runtime");
      return validate(
        plan.custom.output_schema,
        await handler.execute(input, context, connection),
      );
    }
    if (plan.atomic) {
      const { executeTransaction } = await import("./transaction.runtime");
      return executeTransaction(
        plan.atomic,
        input,
        context,
        connection,
        effects,
        (child, parameters) =>
          this.executeInUnitOfWork(
            child,
            parameters,
            context,
            connection,
            effects,
          ),
      );
    }
    const parameters: Row = Object.create(null);
    for (const parameter of plan.read?.parameters ?? []) {
      const value = source(parameter.source, input, context);
      if (value === undefined && !parameter.optional)
        invalid(`Missing query parameter ${parameter.name}`);
      if (value !== undefined) parameters[parameter.name] = value;
    }
    const sql = new Sql(plan, parameters, this.snake);
    const root = plan.read?.root ?? plan.write?.root;
    if (!root) throw new Error("Operation has no persistence plan");
    const alias = sql.alias();
    const scopes = plan.scope.map((binding) => {
      const value = context.policies.get(binding.policy)?.[binding.name];
      if (value === undefined) return deny();
      return { field: binding.field, value };
    });
    if (plan.read) {
      const read = plan.read;
      const where =
        [
          ...sql.predicates(root, alias, read.where),
          ...sql.rules(root, alias, read.rules ?? []),
          ...scopes.map(
            (item) =>
              `${sql.field(root, item.field, alias)} IS NOT DISTINCT FROM ${sql.bind(item.value)}`,
          ),
        ].join(" AND ") || "TRUE";
      const from = ` FROM ${sql.table(root)} ${alias} WHERE ${where}`;
      const limit = read.page
        ? Math.min(
            read.page.max_limit,
            Math.max(1, Math.trunc(Number(parameters[read.page.limit] ?? 50))),
          )
        : undefined;
      const offset = read.page
        ? Math.max(0, Math.trunc(Number(parameters[read.page.offset] ?? 0)))
        : 0;
      if (
        limit !== undefined &&
        (!Number.isSafeInteger(limit) || !Number.isSafeInteger(offset))
      )
        invalid("Invalid page window");
      const shape = sql.shape(root, alias, read.select);
      const selected = await rows(
        connection,
        `SELECT ${shape} AS value${from}${sql.ordering(root, alias, read.order)}${limit === undefined ? "" : ` LIMIT ${sql.bind(limit)} OFFSET ${sql.bind(offset)}`}`,
        sql.values,
      );
      if (!read.many && selected.length > 1)
        throw new Error("Single-result query returned multiple rows");
      if (!selected.length && read.missing)
        throw new PersistenceFailure(read.missing);
      const data = read.many
        ? selected.map((item) => item.value ?? null)
        : (selected[0]?.value ?? null);
      if (!read.envelope) return data;
      // Count uses only predicate bindings, never selected subquery/order/page bindings.
      const totalSql = new Sql(plan, parameters, this.snake);
      const totalAlias = totalSql.alias();
      const totalWhere =
        [
          ...totalSql.predicates(root, totalAlias, read.where),
          ...totalSql.rules(root, totalAlias, read.rules ?? []),
          ...scopes.map(
            (item) =>
              `${totalSql.field(root, item.field, totalAlias)} IS NOT DISTINCT FROM ${totalSql.bind(item.value)}`,
          ),
        ].join(" AND ") || "TRUE";
      const count = await rows(
        connection,
        `SELECT count(*)::text AS total FROM ${totalSql.table(root)} ${totalAlias} WHERE ${totalWhere}`,
        totalSql.values,
      );
      const total = Number(count[0]?.total ?? 0);
      if (!Number.isSafeInteger(total))
        throw new Error("Count exceeds safe integer range");
      const result: Row = Object.create(null);
      for (const [name, member] of Object.entries(read.envelope))
        result[name] =
          member === "rows"
            ? data
            : member === "total"
              ? total
              : member === "limit"
                ? (limit ?? selected.length)
                : member === "offset"
                  ? offset
                  : invalid(`Unsupported envelope ${member}`);
      return result;
    }
    const write = plan.write;
    if (!write) throw new Error("Missing mutation");
    const assignments: {
      field: string;
      value: Json | undefined;
      default: boolean;
    }[] = write.set.map((item) => ({
      field: item.field,
      value: source(item.source, input, context),
      default: item.source.kind === "default",
    }));
    for (const scope of scopes) {
      const assignment = assignments.find((item) => item.field === scope.field);
      if (assignment && !equal(assignment.value, scope.value)) deny();
      if (write.kind === "create" && !assignment)
        assignments.push({ ...scope, default: false });
    }
    const selector = write.select.map((item) => {
      const value = source(item.source, input, context);
      if (value === undefined) return invalid(`Missing selector ${item.field}`);
      return `${sql.field(root, item.field, alias)} IS NOT DISTINCT FROM ${sql.bind(value)}`;
    });
    if (write.kind !== "create")
      selector.push(
        ...scopes.map(
          (item) =>
            `${sql.field(root, item.field, alias)} IS NOT DISTINCT FROM ${sql.bind(item.value)}`,
        ),
      );
    const hooks = plan.hooks ?? [];
    const event =
      write.kind === "create"
        ? "insert"
        : write.kind === "delete"
          ? "delete"
          : "update";
    const managed = hooks.filter(
      (hook) =>
        hook.definition.coverage === "managed-writes" &&
        hook.definition.event === event,
    );
    const recordSelections = sql.schema(root).fields.map((field) => ({
      name: field.name,
      kind: "field" as const,
      column: { path: [], field: field.name },
      path: [],
      select: [],
      order: [],
      where: [],
    }));
    let previous: Row | null = null;
    let current: Row | null = null;
    const changeId = randomUUID();
    if (managed.length) {
      if (write.kind !== "create") {
        const found = await rows(
          connection,
          `SELECT ${sql.shape(root, alias, recordSelections)} AS record FROM ${sql.table(root)} ${alias} WHERE ${selector.join(" AND ")} FOR UPDATE`,
          sql.values,
        );
        if (found.length > 1) invalid("Mutation selected multiple rows");
        previous = found[0]?.record == null ? null : row(found[0].record);
      }
      current = write.kind === "delete" ? null : { ...previous };
      if (current !== null)
        for (const assignment of assignments)
          if (assignment.value !== undefined)
            current[assignment.field] = assignment.value;
    }
    const invokeHooks = async (
      timing: "before" | "after" | "after-commit",
    ): Promise<void> => {
      for (const hook of managed) {
        if (hook.definition.timing !== timing) continue;
        const args = changeInput(
          hook.definition.inputs,
          previous,
          current,
          changeId,
        );
        if (timing === "after-commit")
          await connection.query(
            'INSERT INTO "_dryv"."hook_jobs"(id,plan,input,principal,origin) VALUES($1,$2::jsonb,$3::jsonb,$4,$5::jsonb)',
            [
              changeId + ":" + hook.definition.name,
              JSON.stringify(hook.operation),
              JSON.stringify(args),
              context.principal,
              JSON.stringify(context.origin ?? {}),
            ],
          );
        else {
          const result = await this.executeInUnitOfWork(
            hook.operation,
            args,
            context,
            connection,
            effects,
          );
          effects.push({
            operation: hook.operation.operation,
            input: args,
            result,
            invalidates: hook.operation.invalidates,
          });
        }
      }
    };
    if (write.kind === "create" || previous !== null)
      await invokeHooks("before");
    const present = assignments.filter(
      (item) => item.default || item.value !== undefined,
    );
    let statement: string;
    const expression = (item: (typeof present)[number]): string => {
      if (item.default) return "DEFAULT";
      const field = sql
        .schema(root)
        .fields.find((field) => field.name === item.field);
      const bound = sql.bind(item.value ?? null);
      if (field?.scalar === "geometry" && item.value !== null) {
        if (field.geometry?.srid !== 4326)
          throw new Error(
            "This pack requires an explicit geometry adapter outside SRID 4326",
          );
        return `ST_SetSRID(ST_GeomFromGeoJSON(${bound}::json),4326)`;
      }
      return bound;
    };
    if (write.kind === "create")
      statement = present.length
        ? `INSERT INTO ${sql.table(root)} AS ${alias} (${present.map((item) => sql.field(root, item.field, alias).slice(alias.length + 1)).join(",")}) VALUES (${present.map(expression).join(",")})`
        : `INSERT INTO ${sql.table(root)} AS ${alias} DEFAULT VALUES`;
    else if (write.kind === "delete")
      statement = `DELETE FROM ${sql.table(root)} AS ${alias} WHERE ${selector.join(" AND ")}`;
    else {
      if (!present.length) invalid("Mutation has no supplied assignments");
      statement = `UPDATE ${sql.table(root)} AS ${alias} SET ${present.map((item) => `${sql.field(root, item.field, alias).slice(alias.length + 1)} = ${expression(item)}`).join(",")} WHERE ${selector.join(" AND ")}`;
    }
    const result = await rows(
      connection,
      `${statement} RETURNING ${write.returning ? sql.shape(root, alias, write.returning) : "'null'::jsonb"} AS value${managed.length ? `, ${sql.shape(root, alias, recordSelections)} AS record` : ""}`,
      sql.values,
    );
    if (!result.length && write.missing)
      throw new PersistenceFailure(write.missing);
    if (result.length > 1) invalid("Mutation selected multiple rows"); // transaction rolls the entire mutation back
    if (result.length && managed.length) {
      current = write.kind === "delete" ? null : row(result[0]!.record!);
      await invokeHooks("after");
      await invokeHooks("after-commit");
    }
    const data = result[0]?.value ?? null;
    return write.envelope ? { [write.envelope]: data } : data;
  }
}
