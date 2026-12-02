import { randomUUID, createHash } from "node:crypto";
import {
  MongoClient,
  type ClientSession,
  type Db,
  ObjectId,
  MongoServerError,
} from "mongodb";
import type {
  Plan,
  CacheStore,
  Rule,
  Json,
  Row,
  Step,
  Selection,
  Predicate,
  Order,
  TrustedContext,
  CustomOperationHandler,
} from "./persistence.types";
import {
  json,
  row,
  source,
  checks,
  changeInput,
  validate as fieldValue,
  deny,
  invalid,
  stable,
  PersistenceFailure,
} from "./values.runtime";
import { executeTransaction, validate } from "./transaction.runtime";
export interface MongoUnitOfWork {
  database: Db;
  session: ClientSession;
}
export interface MongoCommitEffect {
  operation: string;
  input: Row;
  result: Json;
  invalidates: string[];
}
export interface MongoReceipt {
  commitAttempts?: number;
  key: string;
}
interface ReceiptDocument {
  _id: string;
  inputHash: string;
  result: Json;
  invalidates: string[];
}
export interface MongoEffects {
  persist(
    unit: MongoUnitOfWork,
    key: string,
    effects: readonly MongoCommitEffect[],
  ): Promise<void>;
  invalidate(operation: string): Promise<void>;
}
function label(error: unknown, name: string): boolean {
  return error instanceof MongoServerError && error.hasErrorLabel(name);
}
/** Native sessions are passed through every call; this adapter never emulates SQL. */
export class MongoPersistenceRuntime {
  constructor(
    readonly client: MongoClient,
    readonly database: Db,
    readonly store: string,
    readonly collections: ReadonlyMap<string, string>,
    readonly custom: ReadonlyMap<string, CustomOperationHandler> = new Map(),
    readonly effects?: MongoEffects,
    readonly cache?: CacheStore,
  ) {}
  schema(plan: Plan, ref: string) {
    const value = plan.schemas.find((item) => item.id === ref);
    const name = this.collections.get(ref);
    if (
      !value?.table ||
      !name ||
      !/^[A-Za-z_][A-Za-z0-9_.-]*$/.test(name) ||
      name.startsWith("system.")
    )
      throw new Error(`Missing or invalid explicit collection mapping ${ref}`);
    return { ...value, table: name };
  }
  field(plan: Plan, ref: string, name: string): string {
    const value = this.schema(plan, ref).fields.find(
      (item) => item.name === name,
    );
    if (!value) throw new Error(`Unknown field ${ref}/${name}`);
    return value.column;
  }
  expression(rule: Rule, plan: Plan, ref: string): Json {
    if (rule.kind === "literal") return { $literal: rule.value ?? null };
    if (rule.kind === "now") return "$$NOW";
    if (rule.kind === "context") {
      if (!["record", "schema"].includes(rule.context) || !rule.path.length)
        throw new Error("Mongo query expressions require local record fields");
      return (
        "$" +
        [this.field(plan, ref, rule.path[0]!), ...rule.path.slice(1)].join(".")
      );
    }
    const args = rule.children.map((child) =>
      this.expression(child, plan, ref),
    );
    if (rule.kind === "not") return { $ne: [args[0]!, true] };
    if (rule.kind === "logical")
      return {
        [rule.operator === "and" ? "$and" : "$or"]: args.map((value) => ({
          $eq: [value, true],
        })),
      };
    const operators: { [key: string]: string } = {
      equal: "$eq",
      "not-equal": "$ne",
      "less-than": "$lt",
      "less-than-or-equal": "$lte",
      "greater-than": "$gt",
      "greater-than-or-equal": "$gte",
      add: "$add",
      subtract: "$subtract",
      multiply: "$multiply",
      divide: "$divide",
    };
    const operator = operators[rule.operator];
    if (!operator) throw new Error("Unsupported Mongo query expression");
    if (rule.kind === "arithmetic")
      return args
        .slice(1)
        .reduce<Json>(
          (left, right) => ({ [operator]: [left, right] }),
          args[0]!,
        );
    if (rule.operator === "equal" || rule.operator === "not-equal")
      return { [operator]: args.map((value) => ({ $ifNull: [value, null] })) };
    return {
      $and: [
        ...args.map((value) => ({ $ne: [{ $ifNull: [value, null] }, null] })),
        { $eq: [{ $type: args[0]! }, { $type: args[1]! }] },
        { [operator]: args },
      ],
    };
  }
  predicate(plan: Plan, ref: string, item: Predicate, parameters: Row): Row {
    if (item.column.path.length)
      throw new Error(
        "Related predicate requires a declared lookup projection",
      );
    const field = "$" + this.field(plan, ref, item.column.field);
    if (item.operator === "null")
      return item.is_null
        ? { $eq: [{ $type: field }, "null"] }
        : {
            $and: [
              { $ne: [{ $type: field }, "missing"] },
              { $ne: [field, null] },
            ],
          };
    if (item.parameter == null || parameters[item.parameter] === undefined) {
      if (item.parameter != null) return { $literal: true };
      throw new Error("Missing predicate parameter");
    }
    const value = parameters[item.parameter]!;
    if (item.operator === "prefix") {
      if (typeof value !== "string") invalid("Prefix requires text");
      return {
        $regexMatch: {
          input: { $ifNull: [field, ""] },
          regex: "^" + String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
        },
      };
    }
    const operator = {
      equal: "$eq",
      "less-than": "$lt",
      "less-than-or-equal": "$lte",
      "greater-than": "$gt",
      "greater-than-or-equal": "$gte",
    }[item.operator];
    if (!operator) throw new Error(`Unsupported predicate ${item.operator}`);
    return { [operator]: [field, { $literal: value }] };
  }
  order(plan: Plan, ref: string, items: Order[]): Row[] {
    if (!items.length) return [];
    const fields: Row = {};
    for (const item of items) {
      if (item.column.path.length)
        throw new Error("Related ordering requires a lookup projection");
      fields[this.field(plan, ref, item.column.field)] =
        item.direction === "asc" ? 1 : -1;
    }
    return [{ $sort: fields }];
  }
  /** Correlated lookups stay inside one aggregation and one participant session. */
  path(plan: Plan, steps: Step[], final: Row[]): Row[] {
    if (!steps.length) return final;
    const [step, ...rest] = steps;
    if (!step) return final;
    const target = this.schema(plan, step.target);
    const pairs = step.matches.length
      ? step.matches
      : [{ source_field: step.source_field, target_field: step.target_field }];
    const vars: Row = {},
      compare: Row[] = [];
    pairs.forEach((pair, index) => {
      vars["v" + index] =
        "$" + this.field(plan, step.source, pair.source_field);
      compare.push({
        $and: [
          { $ne: ["$$v" + index, null] },
          {
            $eq: [
              "$" + this.field(plan, step.target, pair.target_field),
              "$$v" + index,
            ],
          },
        ],
      });
    });
    return [
      {
        $lookup: {
          from: target.table,
          let: vars,
          pipeline: [
            { $match: { $expr: { $and: compare } } },
            ...this.path(plan, rest, final),
          ],
          as: "__dryv_path",
        },
      },
      { $unwind: "$__dryv_path" },
      { $replaceRoot: { newRoot: "$__dryv_path" } },
    ];
  }
  projection(
    plan: Plan,
    ref: string,
    selections: Selection[],
    parameters: Row,
  ): Row[] {
    const stages: Row[] = [],
      projection: Row = { _id: 0 };
    let sequence = 0;
    for (const item of selections) {
      if (item.kind === "expression") {
        if (!item.rule) throw new Error("Missing query expression");
        projection[item.name] = this.expression(item.rule, plan, ref);
        continue;
      }
      if (item.name === "_id")
        throw new Error("Explicit MongoDB _id result binding is required");
      if (item.kind === "field" && item.column && !item.column.path.length) {
        projection[item.name] = "$" + this.field(plan, ref, item.column.field);
        continue;
      }
      const path = item.column?.path ?? item.path;
      const last = path.at(-1);
      if (!last) throw new Error("Missing relationship path");
      let tail: Row[];
      if (item.kind === "field" && item.column)
        tail = [
          {
            $project: {
              _id: 0,
              value: "$" + this.field(plan, last.target, item.column.field),
            },
          },
        ];
      else
        tail = [
          ...(item.where.length
            ? [
                {
                  $match: {
                    $expr: {
                      $and: item.where.map((predicate) =>
                        this.predicate(
                          plan,
                          last.target,
                          predicate,
                          parameters,
                        ),
                      ),
                    },
                  },
                },
              ]
            : []),
          ...this.order(plan, last.target, item.order),
          ...(item.kind === "count"
            ? [{ $count: "value" }]
            : this.projection(plan, last.target, item.select, parameters)),
        ];
      // The first path link is correlated to the current row; subsequent links flatten inside its lookup.
      const first = path[0]!;
      const pairs = first.matches.length
        ? first.matches
        : [
            {
              source_field: first.source_field,
              target_field: first.target_field,
            },
          ];
      const vars: Row = {},
        compare: Row[] = [];
      pairs.forEach((pair, index) => {
        vars["v" + index] = "$" + this.field(plan, ref, pair.source_field);
        compare.push({
          $and: [
            { $ne: ["$$v" + index, null] },
            {
              $eq: [
                "$" + this.field(plan, first.target, pair.target_field),
                "$$v" + index,
              ],
            },
          ],
        });
      });
      const alias = "__dryv_select_" + sequence++;
      stages.push({
        $lookup: {
          from: this.schema(plan, first.target).table,
          let: vars,
          pipeline: [
            { $match: { $expr: { $and: compare } } },
            ...this.path(plan, path.slice(1), tail),
          ],
          as: alias,
        },
      });
      projection[item.name] =
        item.kind === "count"
          ? { $sum: "$" + alias + ".value" }
          : item.kind === "field"
            ? { $ifNull: [{ $arrayElemAt: ["$" + alias + ".value", 0] }, null] }
            : path.some((step) => step.many)
              ? "$" + alias
              : { $ifNull: [{ $arrayElemAt: ["$" + alias, 0] }, null] };
    }
    return [...stages, { $project: projection }];
  }
  async run(
    plan: Plan,
    input: Row,
    context: TrustedContext,
    unit: MongoUnitOfWork,
    effects: MongoCommitEffect[],
  ): Promise<Json> {
    if (plan.native)
      throw new Error("MongoDB cannot execute PostgreSQL native routines");
    if (plan.store !== this.store)
      throw new Error(
        `Operation ${plan.operation} cannot cross canonical stores`,
      );
    if (plan.authenticated && !context.principal) deny();
    for (const policy of plan.policies)
      if (!context.policies.has(policy)) deny();
    for (const field of plan.input_fields) fieldValue(field, input[field.name]);
    for (const name of Object.keys(input))
      if (!plan.input_fields.some((field) => field.name === name))
        invalid(`Unknown input ${name}`);
    checks(plan.checks, input, {});
    if (plan.atomic)
      return executeTransaction(
        plan.atomic,
        input,
        context,
        {},
        effects,
        (child, args) => {
          if (
            plan.atomic?.read_only &&
            (child.write ||
              child.custom?.writes.length ||
              (child.atomic && !child.atomic.read_only))
          )
            throw new Error("Read-only transaction cannot execute writes");
          return this.run(child, args, context, unit, effects);
        },
      );
    if (plan.custom) {
      const handler = this.custom.get(plan.operation);
      if (!handler)
        throw new Error(`Missing custom implementation ${plan.operation}`);
      return validate(
        plan.custom.output_schema,
        await handler.execute(input, context, unit),
      );
    }
    const ref = plan.read?.root ?? plan.write?.root;
    if (!ref) throw new Error("Missing persistence body");
    const schema = this.schema(plan, ref),
      collection = unit.database.collection(schema.table!);
    const match: Row[] = [];
    for (const scope of plan.scope) {
      const value = context.policies.get(scope.policy)?.[scope.name];
      if (value === undefined) return deny();
      match.push({
        $eq: ["$" + this.field(plan, ref, scope.field), { $literal: value }],
      });
    }
    if (plan.read) {
      const read = plan.read,
        parameters: Row = {};
      for (const parameter of read.parameters) {
        const value = source(parameter.source, input, context);
        if (value === undefined && !parameter.optional)
          invalid(`Missing ${parameter.name}`);
        if (value !== undefined) parameters[parameter.name] = value;
      }
      match.push(
        ...(read.rules ?? []).map((rule) => ({
          $eq: [this.expression(rule, plan, ref), true],
        })),
      );
      match.push(
        ...read.where.map((item) =>
          this.predicate(plan, ref, item, parameters),
        ),
      );
      const prefix: Row[] = [{ $match: { $expr: { $and: match } } }],
        pipeline = [...prefix, ...this.order(plan, ref, read.order)];
      let limit = 0,
        offset = 0;
      if (read.page) {
        const requested = parameters[read.page.limit] ?? read.page.max_limit,
          start = parameters[read.page.offset] ?? 0;
        if (
          typeof requested !== "number" ||
          !Number.isInteger(requested) ||
          requested < 1 ||
          typeof start !== "number" ||
          !Number.isInteger(start) ||
          start < 0
        )
          invalid("Invalid pagination");
        limit = Math.min(Number(requested), read.page.max_limit);
        offset = Number(start);
        if (offset) pipeline.push({ $skip: offset });
        pipeline.push({ $limit: limit });
      }
      if (!read.many) pipeline.push({ $limit: 2 });
      pipeline.push(...this.projection(plan, ref, read.select, parameters));
      const rows = json(
        await collection
          .aggregate(pipeline, { session: unit.session })
          .toArray(),
      );
      if (!Array.isArray(rows)) throw new Error("Expected rows");
      if (!read.many) {
        if (rows.length > 1) invalid("Read selected multiple rows");
        if (!rows.length && read.missing)
          throw new PersistenceFailure(read.missing);
        return rows[0] ?? null;
      }
      if (read.envelope) {
        const rawTotal = await collection
          .aggregate([...prefix, { $count: "total" }], {
            session: unit.session,
          })
          .next();
        const totalRow = rawTotal === null ? null : row(json(rawTotal));
        const total = totalRow?.total ?? 0;
        if (typeof total !== "number" || !Number.isSafeInteger(total))
          invalid("Count exceeds the declared integer representation");
        const output: Row = {};
        for (const [key, value] of Object.entries(read.envelope))
          output[key] =
            value === "items"
              ? rows
              : value === "total"
                ? total
                : value === "limit"
                  ? limit
                  : offset;
        return output;
      }
      return rows;
    }
    const write = plan.write!;
    for (const assignment of write.select) {
      const value = source(assignment.source, input, context);
      if (value === undefined) return invalid("Missing selector");
      match.push({
        $eq: [
          "$" + this.field(plan, ref, assignment.field),
          { $literal: value },
        ],
      });
    }
    const rawExisting =
      write.kind === "create"
        ? []
        : await collection
            .aggregate(
              [{ $match: { $expr: { $and: match } } }, { $limit: 2 }],
              { session: unit.session },
            )
            .toArray();
    const existing = rawExisting.map((raw) => {
      const { _id, ...fields } = raw;
      if (!(_id instanceof ObjectId))
        throw new Error(
          "Explicit decoding is required for custom MongoDB identity types",
        );
      return { nativeId: _id, fields: row(json(fields)) };
    });
    if (existing.length > 1) invalid("Mutation selected multiple documents");
    if (write.kind !== "create" && !existing.length) {
      if (write.missing) throw new PersistenceFailure(write.missing);
      return null;
    }
    const changes: Row = {};
    for (const assignment of write.set) {
      const value = source(assignment.source, input, context);
      if (value !== undefined)
        changes[this.field(plan, ref, assignment.field)] = value;
    }
    if (write.kind === "create")
      for (const field of schema.fields)
        if (changes[field.column] === undefined && field.default != null)
          changes[field.column] = field.default;
    const previous = existing[0];
    const event =
      write.kind === "create"
        ? "insert"
        : write.kind === "delete"
          ? "delete"
          : "update";
    const logical = (record: Row): Row =>
      Object.fromEntries(
        schema.fields
          .filter((field) => record[field.column] !== undefined)
          .map((field) => [field.name, record[field.column]!]),
      );
    const current =
      write.kind === "delete"
        ? null
        : logical({ ...previous?.fields, ...changes });
    const changeId = randomUUID();
    const hooks = plan.hooks ?? [];
    const invokeHooks = async (
      timing: "before" | "after" | "after-commit",
    ): Promise<void> => {
      for (const hook of hooks) {
        if (
          hook.definition.coverage !== "managed-writes" ||
          hook.definition.event !== event ||
          hook.definition.timing !== timing
        )
          continue;
        const args = changeInput(
          hook.definition.inputs,
          previous ? logical(previous.fields) : null,
          current,
          changeId,
        );
        if (timing === "after-commit") {
          await unit.database.collection("_dryv_hook_jobs").insertOne(
            {
              id: changeId + ":" + hook.definition.name,
              operation: hook.operation.operation,
              digest: createHash("sha256")
                .update(stable(json(hook.operation)))
                .digest("hex"),
              origin: context.origin ?? {},
              input: args,
              principal: context.principal,
              status: "pending",
            },
            { session: unit.session },
          );
        } else {
          const result = await this.run(
            hook.operation,
            args,
            context,
            unit,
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
    await invokeHooks("before");
    if (write.kind === "create") {
      for (const field of schema.fields)
        if (changes[field.column] === undefined && field.default != null)
          changes[field.column] = field.default;
      checks(schema.checks, {}, logical(changes));
      await collection.insertOne({ ...changes }, { session: unit.session });
    } else if (write.kind === "delete")
      await collection.deleteOne(
        { _id: previous!.nativeId },
        { session: unit.session },
      );
    else {
      checks(schema.checks, {}, logical({ ...previous!.fields, ...changes }));
      await collection.updateOne(
        { _id: previous!.nativeId },
        { $set: changes },
        { session: unit.session },
      );
    }
    await invokeHooks("after");
    await invokeHooks("after-commit");
    let result: Json = null;
    if (write.returning) {
      const data =
        write.kind === "delete"
          ? previous?.fields
          : { ...previous?.fields, ...changes };
      if (!data) throw new Error("Missing mutation result");
      const output: Row = {};
      for (const item of write.returning) {
        if (item.kind !== "field" || !item.column || item.column.path.length)
          throw new Error("Mutation return requires direct fields");
        const value = data[this.field(plan, ref, item.column.field)];
        if (value !== undefined) output[item.name] = json(value);
      }
      result = write.envelope ? { [write.envelope]: output } : output;
    }
    return result;
  }
  async execute(
    plan: Plan,
    inputValue: unknown,
    context: TrustedContext,
    receipt?: MongoReceipt,
  ): Promise<Json> {
    if (plan.native)
      throw new Error("MongoDB cannot execute PostgreSQL native routines");
    if (plan.store !== this.store)
      throw new Error(
        "Selected MongoDB runtime does not own this canonical store",
      );
    if (plan.authenticated && !context.principal) deny();
    for (const policy of plan.policies)
      if (!context.policies.has(policy)) deny();
    if (plan.required_runtime_features.includes("idempotency") && !receipt)
      throw new Error("Explicit idempotency receipt required");
    if (plan.atomic?.isolation && plan.atomic.isolation !== "snapshot")
      throw new Error(
        `MongoDB does not support isolation ${plan.atomic.isolation}`,
      );
    if (
      plan.required_runtime_features.some(
        (feature) =>
          !this.effects ||
          !["events", "idempotency", "retry"].includes(feature),
      )
    )
      throw new Error("Missing explicit durable adapter");
    const input = row(json(inputValue)),
      key = receipt?.key ?? randomUUID(),
      attempts = plan.retry_attempts ?? 1;
    const inputHash = createHash("sha256")
      .update(
        stable({
          operation: plan.operation,
          definition: json(plan),
          input,
          principal: context.principal,
          policies: Object.fromEntries(context.policies),
        }),
      )
      .digest("hex");
    for (const field of plan.input_fields) fieldValue(field, input[field.name]);
    for (const name of Object.keys(input))
      if (!plan.input_fields.some((field) => field.name === name))
        invalid(`Unknown input ${name}`);
    checks(plan.checks, input, {});
    let cacheKey: string | undefined;
    if (plan.read && plan.cache_seconds && this.cache) {
      cacheKey =
        "dryv:" +
        plan.operation +
        ":" +
        (await this.cache.version(plan.operation)) +
        ":" +
        createHash("sha256")
          .update(
            stable({
              input,
              principal: context.principal,
              policies: Object.fromEntries(context.policies),
              store: this.store,
              database: this.database.databaseName,
            }),
          )
          .digest("hex");
      const cached = await this.cache.get(cacheKey);
      if (cached !== null) return json(JSON.parse(cached));
    }
    const session = this.client.startSession();
    try {
      for (let attempt = 0; ; attempt++) {
        const effects: MongoCommitEffect[] = [];
        session.startTransaction({
          readConcern: { level: "snapshot" },
          writeConcern: { w: "majority" },
          readPreference: "primary",
          ...(plan.timeout_seconds
            ? { maxCommitTimeMS: plan.timeout_seconds * 1000 }
            : {}),
        });
        const unit = { database: this.database, session };
        try {
          const receipts =
            this.database.collection<ReceiptDocument>("_dryv_receipts");
          if (receipt) {
            const prior = await receipts.findOne({ _id: key }, { session });
            if (prior) {
              if (prior.inputHash !== inputHash)
                throw new Error("Idempotency scope mismatch");
              await session.abortTransaction();
              if (this.effects)
                for (const operation of prior.invalidates)
                  await this.effects.invalidate(operation);
              return json(prior.result);
            }
          }
          const result = await this.run(plan, input, context, unit, effects);
          effects.push({
            operation: plan.operation,
            input,
            result,
            invalidates: plan.invalidates,
          });
          if (this.effects) await this.effects.persist(unit, key, effects);
          if (receipt)
            await receipts.insertOne(
              {
                _id: key,
                inputHash,
                result,
                invalidates: [
                  ...new Set(effects.flatMap((item) => item.invalidates)),
                ],
              },
              { session },
            );
          for (let commit = 0; ; commit++) {
            try {
              await session.commitTransaction();
              break;
            } catch (error) {
              if (
                !label(error, "UnknownTransactionCommitResult") ||
                commit + 1 >= (receipt?.commitAttempts ?? attempts)
              )
                throw error;
            }
          }
          for (const op of new Set(
            effects.flatMap((item) => item.invalidates),
          )) {
            if (this.effects) await this.effects.invalidate(op);
            else if (this.cache) await this.cache.invalidate(op);
          }
          if (cacheKey && plan.cache_seconds && this.cache)
            await this.cache.set(
              cacheKey,
              JSON.stringify(result),
              plan.cache_seconds,
            );
          return result;
        } catch (error) {
          if (
            session.inTransaction() &&
            !label(error, "UnknownTransactionCommitResult")
          ) {
            try {
              await session.abortTransaction();
            } catch {
              /* Preserve the original failure and uncertainty. */
            }
          }
          if (
            !label(error, "TransientTransactionError") ||
            attempt + 1 >= attempts
          )
            throw error;
          await new Promise((resolve) =>
            setTimeout(resolve, (plan.retry_backoff ?? 0) * 1000),
          );
        }
      }
    } finally {
      await session.endSession();
    }
  }
}

export { PersistenceFailure } from "./values.runtime";
export abstract class PersistencePolicyResolver {
  abstract resolve(operation: string): Promise<TrustedContext>;
}
