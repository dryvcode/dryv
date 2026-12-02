import { createHash } from "node:crypto";
import type { Db } from "mongodb";
import type { Plan, Row, Json } from "./persistence.types";
import type { MongoPersistenceRuntime } from "./mongodb.runtime";
import { json, row, stable } from "./values.runtime";
export interface StoredView {
  id: string;
  namespace: string;
  name: string;
  materialized: boolean;
  read: Plan;
  dependencies: string[];
}
export interface DatabaseObjects {
  store: string;
  backend: string;
  views: StoredView[];
  routines: { id: string }[];
  collections?: CollectionDefinition[];
  hooks?: {
    id: string;
    schema: import("./persistence.types").Schema;
    hook: import("./persistence.types").HookPlan;
  }[];
  implementations?: { operation: string; module: string; symbol: string }[];
}
interface ViewEvidence {
  _id: string;
  definition: string;
  desired: string;
  name: string;
  materialized: boolean;
}
/** Native commands have no SQL transaction semantics; deployment is restartable per object. */
export class MongoDatabaseObjects {
  constructor(
    readonly runtime: MongoPersistenceRuntime,
    readonly namespaces: ReadonlyMap<string, string> = new Map(),
    readonly names: ReadonlyMap<string, string> = new Map(),
  ) {}
  physical(view: StoredView): StoredView {
    const namespace = this.namespaces.get(view.namespace) ?? view.namespace;
    if (namespace !== this.runtime.database.databaseName)
      throw new Error(
        "Logical view namespace requires an explicit mapping to the selected MongoDB database",
      );
    return { ...view, namespace, name: this.names.get(view.id) ?? view.name };
  }
  pipeline(view: StoredView): Row[] {
    const read = view.read.read;
    if (
      !read ||
      read.parameters.length ||
      read.page ||
      read.order.length ||
      view.read.scope.length ||
      view.read.policies.length ||
      view.read.authenticated
    )
      throw new Error("Views require parameterless context-free reads");
    return [
      ...((read.rules ?? []).length
        ? [
            {
              $match: {
                $expr: {
                  $and: (read.rules ?? []).map((rule) => ({
                    $eq: [
                      this.runtime.expression(rule, view.read, read.root),
                      true,
                    ],
                  })),
                },
              },
            },
          ]
        : []),
      ...(read.where.length
        ? [
            {
              $match: {
                $expr: {
                  $and: read.where.map((item) =>
                    this.runtime.predicate(view.read, read.root, item, {}),
                  ),
                },
              },
            },
          ]
        : []),
      ...this.runtime.projection(view.read, read.root, read.select, {}),
    ];
  }
  async observe(database: Db, name: string): Promise<string | null> {
    const observed = await database
      .listCollections({ name }, { nameOnly: false })
      .toArray();
    if (!observed.length) return null;
    if (observed.length !== 1) throw new Error("Ambiguous collection identity");
    const raw = observed[0]!;
    const item = row(
      json({
        type: raw.type,
        options: {
          viewOn: raw.options?.viewOn ?? null,
          pipeline: raw.options?.pipeline ?? [],
        },
      }),
    );
    const type = item.type;
    const options = item.options === undefined ? {} : row(item.options);
    return stable({
      type: type ?? null,
      viewOn: options.viewOn ?? null,
      pipeline: options.pipeline ?? [],
    });
  }
  async reconcile(
    plan: DatabaseObjects,
    allowDestructive = false,
  ): Promise<void> {
    if (plan.backend !== "mongodb" || plan.store !== this.runtime.store)
      throw new Error("Database object target mismatch");
    if (plan.routines.length)
      throw new Error("MongoDB native routines are unsupported");
    if (plan.collections)
      await reconcileMongoCollections(
        this.runtime,
        plan.collections,
        allowDestructive,
      );
    const database = this.runtime.database,
      ledger = database.collection<ViewEvidence>("_dryv_objects");
    const prior = await ledger.find({}).sort({ _id: 1 }).toArray(),
      desired = new Set(plan.views.map((view) => view.id));
    for (const old of prior) {
      if ((await this.observe(database, old.name)) !== old.definition)
        throw new Error(`Database drift at ${old._id}`);
      if (!desired.has(old._id)) {
        if (!allowDestructive)
          throw new Error(`Removal requires explicit intervention: ${old._id}`);
        await database.collection(old.name).drop();
        await ledger.deleteOne({ _id: old._id });
      }
    }
    for (const logical of plan.views) {
      const view = this.physical(logical);
      if (view.namespace !== database.databaseName)
        throw new Error(
          "View namespace must explicitly select the MongoDB database",
        );
      if (
        !/^[A-Za-z_][A-Za-z0-9_.-]*$/.test(view.name) ||
        view.name.startsWith("system.")
      )
        throw new Error("Invalid view identity");
      const pipeline = this.pipeline(view),
        source = this.runtime.schema(view.read, view.read.read!.root).table;
      const digest = createHash("sha256")
          .update(stable(json(view)))
          .digest("hex"),
        old = prior.find((item) => item._id === view.id);
      if (old?.desired === digest) continue;
      if (old) {
        if (!allowDestructive)
          throw new Error(
            `Replacement requires explicit intervention: ${view.id}`,
          );
        await database.collection(old.name).drop();
      } else if ((await this.observe(database, view.name)) !== null)
        throw new Error(`Unmanaged object collision: ${view.id}`);
      if (view.materialized) {
        await database.createCollection(view.name);
        await database
          .collection(source)
          .aggregate([...pipeline, { $out: view.name }])
          .toArray();
      } else
        await database.createCollection(view.name, {
          viewOn: source,
          pipeline,
        });
      const definition = await this.observe(database, view.name);
      if (definition === null)
        throw new Error("Object creation was not observed");
      await ledger.replaceOne(
        { _id: view.id },
        {
          name: view.name,
          definition,
          desired: digest,
          materialized: view.materialized,
        },
        { upsert: true },
      );
    }
  }
  async refresh(logical: StoredView): Promise<void> {
    const view = this.physical(logical);
    if (!view.materialized) throw new Error("Refresh requires materialization");
    if (view.namespace !== this.runtime.database.databaseName)
      throw new Error("Refresh database mismatch");
    const plan = view.read,
      read = plan.read;
    if (!read) throw new Error("Missing read plan");
    await this.runtime.database
      .collection(this.runtime.schema(plan, read.root).table)
      .aggregate([...this.pipeline(view), { $out: view.name }])
      .toArray();
  }
}

export interface CollectionDefinition {
  id: string;
  name: string;
  schema: import("./persistence.types").Schema;
  primary_key: string[];
  indexes: { name: string; fields: string[]; unique: boolean }[];
}
interface CollectionEvidence {
  _id: string;
  signature: string;
  definition: string;
  indexes: string;
}
function collectionValidator(
  runtime: MongoPersistenceRuntime,
  definition: CollectionDefinition,
): Row {
  const properties: Row = { _id: { bsonType: "objectId" } },
    required: string[] = [];
  for (const field of definition.schema.fields) {
    if (
      field.scalar === "decimal" ||
      field.scalar === "geometry" ||
      field.scalar === "schema" ||
      field.scalar === "json"
    )
      throw new Error(
        `Explicit MongoDB schema mapping required for ${field.scalar}`,
      );
    const type: Json =
      field.scalar === "integer"
        ? ["int", "long", "double"]
        : field.scalar === "float"
          ? "double"
          : field.scalar === "boolean"
            ? "bool"
            : "string";
    let value: Row = { bsonType: type };
    if (field.values.length) value.enum = field.values;
    if (field.min_length != null) value.minLength = field.min_length;
    if (field.max_length != null) value.maxLength = field.max_length;
    if (field.minimum != null) value.minimum = field.minimum;
    if (field.maximum != null) value.maximum = field.maximum;
    if (field.scalar === "integer") value.multipleOf = 1;
    if (field.multiple_of != null) value.multipleOf = field.multiple_of;
    if (field.patterns.length > 1)
      throw new Error("Multiple field patterns require a MongoDB mapping");
    if (field.patterns.length) value.pattern = field.patterns[0]!;
    if (field.scalar === "uuid")
      value.pattern =
        "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$";
    if (field.scalar === "date") value.pattern = "^[0-9]{4}-[0-9]{2}-[0-9]{2}$";
    if (field.scalar === "instant")
      value.pattern = "(Z|[+-][0-9]{2}:[0-9]{2})$";
    if (field.array)
      value = {
        bsonType: "array",
        items: value,
        ...(field.min_items == null ? {} : { minItems: field.min_items }),
        ...(field.max_items == null ? {} : { maxItems: field.max_items }),
      };
    if (field.nullable) value = { anyOf: [value, { bsonType: "null" }] };
    properties[field.column] = value;
    if (!field.optional || definition.primary_key.includes(field.name))
      required.push(field.column);
  }

  const validator: Row = {
    $jsonSchema: {
      bsonType: "object",
      properties,
      required,
      additionalProperties: false,
    },
  };
  const temporal: Json[] = definition.schema.fields
    .filter((field) => field.scalar === "date" || field.scalar === "instant")
    .map((field) => {
      if (field.array)
        throw new Error(
          "Temporal array validation requires an explicit MongoDB mapping",
        );
      const source = "$" + field.column;
      const parsed = {
        $dateFromString: {
          dateString: source,
          onError: null,
          onNull: null,
          ...(field.scalar === "date" ? { format: "%Y-%m-%d" } : {}),
        },
      };
      const valid: Json =
        field.scalar === "date"
          ? {
              $and: [
                { $ne: [parsed, null] },
                {
                  $eq: [
                    {
                      $dateToString: {
                        date: parsed,
                        format: "%Y-%m-%d",
                        onNull: null,
                      },
                    },
                    source,
                  ],
                },
              ],
            }
          : { $ne: [parsed, null] };
      return {
        $or: [
          ...(field.optional ? [{ $eq: [{ $type: source }, "missing"] }] : []),
          ...(field.nullable ? [{ $eq: [source, null] }] : []),
          valid,
        ],
      };
    });
  if (!definition.schema.checks.length && !temporal.length) return validator;
  const plan: Plan = {
    operation: "schema-validation",
    transaction: false,
    cache_seconds: null,
    invalidates: [],
    store: runtime.store,
    schemas: [definition.schema],
    input: null,
    input_fields: [],
    read: null,
    write: null,
    authenticated: false,
    policies: [],
    scope: [],
    checks: [],
    failures: [],
    required_runtime_features: [],
  };
  return {
    $and: [
      validator,
      {
        $expr: {
          $and: [
            ...temporal,
            ...definition.schema.checks.map((check) => ({
              $eq: [runtime.expression(check.rule, plan, definition.id), true],
            })),
          ],
        },
      },
    ],
  };
}
/** Foundation operations are explicit typed driver commands, separate from business sessions. */
export async function reconcileMongoCollections(
  runtime: MongoPersistenceRuntime,
  definitions: CollectionDefinition[],
  allowDestructive = false,
): Promise<void> {
  const ledger =
    runtime.database.collection<CollectionEvidence>("_dryv_collections");
  for (const definition of definitions) {
    const name = runtime.collections.get(definition.id);
    if (!name || name !== definition.name)
      throw new Error(
        "Foundation requires matching explicit collection mappings",
      );
    const validator = collectionValidator(runtime, definition),
      signature = createHash("sha256")
        .update(stable(json(definition)))
        .digest("hex");
    const prior = await ledger.findOne({ _id: definition.id }),
      observed = await runtime.database
        .listCollections({ name }, { nameOnly: false })
        .toArray();
    const decode = (): string => {
      const options = observed[0]?.options;
      return stable(
        json({
          validator: options?.validator ?? {},
          validationLevel: options?.validationLevel ?? "strict",
          validationAction: options?.validationAction ?? "error",
        }),
      );
    };
    const indexEvidence = async (): Promise<string> =>
      stable(
        json(
          (await runtime.database.collection(name).listIndexes().toArray())
            .filter((index) => index.name !== "_id_")
            .map((index) => ({
              name: index.name,
              key: index.key,
              unique: index.unique ?? false,
              sparse: index.sparse ?? false,
              partial: index.partialFilterExpression ?? null,
            }))
            .sort((left, right) =>
              String(left.name).localeCompare(String(right.name)),
            ),
        ),
      );
    if (prior) {
      if (
        !observed.length ||
        decode() !== prior.definition ||
        (await indexEvidence()) !== prior.indexes
      )
        throw new Error(`Collection drift at ${definition.id}`);
      if (prior.signature === signature) continue;
      if (!allowDestructive)
        throw new Error(
          "Collection validator/index changes require explicit intervention",
        );
      await runtime.database.command({
        collMod: name,
        validator,
        validationLevel: "strict",
        validationAction: "error",
      });
    } else {
      if (observed.length)
        throw new Error(`Unmanaged collection collision at ${definition.id}`);
      await runtime.database.createCollection(name, {
        validator,
        validationLevel: "strict",
        validationAction: "error",
      });
    }
    const native = runtime.database.collection(name);
    const field = (logical: string): string => {
      const value = definition.schema.fields.find(
        (field) => field.name === logical,
      );
      if (!value) throw new Error("Unknown index field");
      return value.column;
    };
    if (definition.primary_key.length)
      await native.createIndex(
        Object.fromEntries(
          definition.primary_key.map((name) => [field(name), 1]),
        ),
        { name: "dryv_primary", unique: true },
      );
    for (const index of definition.indexes)
      await native.createIndex(
        Object.fromEntries(index.fields.map((name) => [field(name), 1])),
        { name: index.name, unique: index.unique },
      );
    const current = (
      await runtime.database
        .listCollections({ name }, { nameOnly: false })
        .toArray()
    )[0]?.options;
    const evidence = stable(
      json({
        validator: current?.validator ?? {},
        validationLevel: current?.validationLevel ?? "strict",
        validationAction: current?.validationAction ?? "error",
      }),
    );
    await ledger.replaceOne(
      { _id: definition.id },
      { signature, definition: evidence, indexes: await indexEvidence() },
      { upsert: true },
    );
  }
  const expected = new Set(definitions.map((value) => value.id));
  for (const previous of await ledger.find({}).toArray())
    if (!expected.has(previous._id))
      throw new Error(
        `Collection removal requires a reviewed data migration: ${previous._id}`,
      );
}
