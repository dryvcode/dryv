import { afterAll, beforeAll, expect, test } from "bun:test";
import { randomUUID } from "node:crypto";
import { MongoClient } from "mongodb";
import {
  MongoPersistenceRuntime,
  type MongoCommitEffect,
} from "#runtime/mongodb.runtime";
import type { Json, TrustedContext } from "#runtime/persistence.types";
import { plans } from "#generated/plans";
const url = process.env.DRYV_MONGODB_TEST_URL;
const live = url ? test : test.skip;
const client = new MongoClient(url ?? "mongodb://127.0.0.1:1", {
  serverSelectionTimeoutMS: 5000,
  heartbeatFrequencyMS: 500,
  monitorCommands: true,
});
const database = client.db("dryv_portable_" + randomUUID().replaceAll("-", ""));
const context: TrustedContext = {
  principal: "actor",
  policies: new Map([["#/policies/demo.Fresh", { value: "created" }]]),
};
const effects: MongoCommitEffect[] = [];
const invalidations: string[] = [];
const runtime = new MongoPersistenceRuntime(
  client,
  database,
  "main",
  new Map([["#/schemas/Item", "items"]]),
  new Map(),
  {
    async persist(unit, key, items) {
      for (const [index, item] of items.entries()) {
        await unit.database
          .collection("outbox")
          .insertOne(
            { key, index, operation: item.operation, result: item.result },
            { session: unit.session },
          );
        effects.push(item);
      }
    },
    async invalidate(operation) {
      invalidations.push(operation);
    },
  },
);
beforeAll(async () => {
  if (!url) return;
  await client.connect();
  await database.createCollection("items");
  await database.collection("items").createIndex({ id: 1 }, { unique: true });
});
afterAll(async () => {
  if (url) {
    await database.dropDatabase();
    await client.close();
  }
});
live(
  "the canonical ordered transaction writes and reads through one MongoDB session",
  async () => {
    const result = await runtime.execute(
      plans.AtomicQuiet!,
      { id: "mongo-ordered", value: "first" },
      context,
      { key: "ordered" },
    );
    expect(result).toEqual({ id: "mongo-ordered", value: "first" });
    expect(
      await database
        .collection("items")
        .countDocuments({ id: "mongo-ordered" }),
    ).toBe(1);
    expect(
      await runtime.execute(
        plans.AtomicQuiet!,
        { id: "mongo-ordered", value: "first" },
        context,
        { key: "ordered" },
      ),
    ).toEqual(result);
    await expect(
      runtime.execute(
        plans.AtomicQuiet!,
        { id: "mongo-ordered", value: "changed" },
        context,
        { key: "ordered" },
      ),
    ).rejects.toThrow("scope mismatch");
  },
);
live(
  "an intermediate failure discards business rows, receipts and persisted outboxes",
  async () => {
    const before = await database.collection("outbox").countDocuments();
    const count = invalidations.length;
    await expect(
      runtime.execute(
        plans.AtomicRollback!,
        { id: "mongo-rollback", value: "discard" },
        context,
        { key: "rollback" },
      ),
    ).rejects.toMatchObject({ failure: { code: "rejected" } });
    expect(
      await database
        .collection("items")
        .countDocuments({ id: "mongo-rollback" }),
    ).toBe(0);
    expect(await database.collection("outbox").countDocuments()).toBe(before);
    expect(
      await database
        .collection<{ _id: string }>("_dryv_receipts")
        .countDocuments({ _id: "rollback" }),
    ).toBe(0);
    expect(invalidations.length).toBe(count);
  },
);
live(
  "snapshot composition joins nested programs and rejects savepoints",
  async () => {
    expect(
      await runtime.execute(
        plans.AtomicNested!,
        { id: "mongo-nested", value: "nested" },
        context,
      ),
    ).toEqual({ id: "mongo-nested", value: "nested" });
    await expect(
      runtime.execute(
        plans.AtomicSavepoint!,
        { id: "mongo-savepoint", value: "invalid" },
        context,
      ),
    ).rejects.toThrow("savepoints");
    expect(
      await database
        .collection("items")
        .countDocuments({ id: "mongo-savepoint" }),
    ).toBe(0);
  },
);
live(
  "native driver read and write failures preserve transaction rollback",
  async () => {
    await expect(
      runtime.execute(
        plans.AtomicQuiet!,
        { id: "mongo-ordered", value: "duplicate" },
        context,
      ),
    ).rejects.toMatchObject({ code: 11000 });
    expect(
      (await database.collection("items").findOne({ id: "mongo-ordered" }))
        ?.value,
    ).toBe("first");
    const invalid = structuredClone(plans.AtomicQuiet!);
    if (!invalid.atomic) throw new Error("Expected atomic body");
    invalid.atomic.output_schema = { not: {} };
    await expect(
      runtime.execute(
        invalid,
        { id: "mongo-invalid-output", value: "invalid" },
        context,
      ),
    ).rejects.toThrow("violates");
    expect(
      await database
        .collection("items")
        .countDocuments({ id: "mongo-invalid-output" }),
    ).toBe(0);
  },
);

live("transient server failures restart the outer MongoDB unit", async () => {
  await client.db("admin").command({
    configureFailPoint: "failCommand",
    mode: { times: 1 },
    data: {
      failCommands: ["insert"],
      errorCode: 112,
      errorLabels: ["TransientTransactionError"],
    },
  });
  const result = await runtime.execute(
    plans.AtomicQuiet!,
    { id: "mongo-transient", value: "retry" },
    context,
    { key: "transient" },
  );
  expect(result).toEqual({ id: "mongo-transient", value: "retry" });
  expect(
    await database
      .collection("items")
      .countDocuments({ id: "mongo-transient" }),
  ).toBe(1);
});

live(
  "uncertain commit resolution never replays committed business writes",
  async () => {
    let inserts = 0;
    const observe = (event: import("mongodb").CommandStartedEvent) => {
      if (event.commandName === "insert" && event.command.insert === "items")
        inserts++;
    };
    client.on("commandStarted", observe);
    try {
      await client.db("admin").command({
        configureFailPoint: "failCommand",
        mode: { times: 1 },
        data: {
          failCommands: ["commitTransaction"],
          errorCode: 91,
          errorLabels: ["UnknownTransactionCommitResult"],
        },
      });
      const result = await runtime.execute(
        plans.AtomicQuiet!,
        { id: "mongo-uncertain", value: "commit" },
        context,
        { key: "uncertain" },
      );
      expect(result).toEqual({ id: "mongo-uncertain", value: "commit" });
      expect(inserts).toBe(1);
      expect(
        await database
          .collection("items")
          .countDocuments({ id: "mongo-uncertain" }),
      ).toBe(1);
    } finally {
      client.off("commandStarted", observe);
    }
  },
);

live(
  "MongoDB custom implementations receive the native transaction session",
  async () => {
    const plan = structuredClone(plans.AtomicQuiet!);
    const call = plan.atomic?.steps[0]?.operation;
    if (!call || !plan.atomic) throw new Error("Missing transaction body");
    call.write = null;
    call.custom = {
      reads: [],
      writes: ["#/stores/main"],
      output_schema: plan.atomic.steps[0]!.output_schema,
    };
    const custom = new MongoPersistenceRuntime(
      client,
      database,
      "main",
      new Map([["#/schemas/Item", "items"]]),
      new Map([
        [
          call.operation,
          {
            async execute(input, trusted, unit) {
              expect(trusted.principal).toBe("actor");
              await unit.database
                .collection("items")
                .insertOne({ ...input }, { session: unit.session });
              return input;
            },
          },
        ],
      ]),
    );
    expect(
      await custom.execute(
        plan,
        { id: "mongo-custom", value: "custom" },
        context,
      ),
    ).toEqual({ id: "mongo-custom", value: "custom" });
    call.custom.output_schema = { not: {} };
    await expect(
      custom.execute(
        plan,
        { id: "mongo-custom-invalid", value: "bad" },
        context,
      ),
    ).rejects.toThrow("violates");
    expect(
      await database
        .collection("items")
        .countDocuments({ id: "mongo-custom-invalid" }),
    ).toBe(0);
  },
);

live("missing trusted policies fail before MongoDB writes", async () => {
  await expect(
    runtime.execute(
      plans.AtomicQuiet!,
      { id: "mongo-denied", value: "denied" },
      { principal: "actor", policies: new Map() },
    ),
  ).rejects.toMatchObject({ failure: { code: "forbidden" } });
  expect(
    await database.collection("items").countDocuments({ id: "mongo-denied" }),
  ).toBe(0);
});

live(
  "query-backed views and replacement materializations reconcile and detect drift",
  async () => {
    const { MongoDatabaseObjects } = await import("#runtime/objects.runtime");
    const read = structuredClone(plans.ReadItem!);
    if (!read.read) throw new Error("Missing read");
    read.read.parameters = [];
    read.read.where = [];
    read.read.many = true;
    read.policies = [];
    read.cache_seconds = null;
    read.authenticated = false;
    const view = {
      id: "#/schemas/Item/views/current_items",
      namespace: database.databaseName,
      name: "current_items",
      materialized: false,
      read,
      dependencies: ["#/schemas/Item"],
    };
    const materialized = {
      ...view,
      id: "#/schemas/Item/views/item_snapshot",
      name: "item_snapshot",
      materialized: true,
    };
    const plan = {
      store: "main",
      backend: "mongodb",
      views: [view, materialized],
      routines: [],
    };
    const objects = new MongoDatabaseObjects(runtime);
    await objects.reconcile(plan);
    await objects.reconcile(plan);
    expect(
      (
        await database
          .collection("current_items")
          .findOne({ id: "mongo-ordered" })
      )?.value,
    ).toBe("first");
    await database
      .collection("items")
      .insertOne({ id: "mongo-refresh", value: "later" });
    expect(
      await database
        .collection("item_snapshot")
        .countDocuments({ id: "mongo-refresh" }),
    ).toBe(0);
    await objects.refresh(materialized);
    expect(
      await database
        .collection("item_snapshot")
        .countDocuments({ id: "mongo-refresh" }),
    ).toBe(1);
    await expect(objects.reconcile({ ...plan, views: [view] })).rejects.toThrow(
      "intervention",
    );
    await objects.reconcile({ ...plan, views: [view] }, true);
    await database.command({
      collMod: "current_items",
      viewOn: "items",
      pipeline: [{ $match: { id: "tampered" } }],
    });
    await expect(objects.reconcile({ ...plan, views: [view] })).rejects.toThrow(
      "drift",
    );
    await database.command({
      collMod: "current_items",
      viewOn: "items",
      pipeline: objects.pipeline(view),
    });
  },
);

live(
  "MongoDB managed hooks join the session and after-commit reactions resume durably",
  async () => {
    const { MongoChangeReactions, drainMongoHookJobs } =
      await import("#runtime/reactions.runtime");
    const { createHash } = await import("node:crypto");
    const { stable, json } = await import("#runtime/values.runtime");
    const plan = structuredClone(plans.AtomicQuiet!);
    const child = plan.atomic?.steps[0]?.operation;
    if (!child) throw new Error("Missing write");
    const read = structuredClone(plans.ReadItem!);
    read.policies = [];
    read.cache_seconds = null;
    const definition = {
      name: "ReadInserted",
      event: "insert" as const,
      timing: "after" as const,
      coverage: "managed-writes" as const,
      operation: { $ref: read.operation },
      inputs: { id: { source: "current" as const, path: ["id"] } },
    };
    child.hooks = [{ definition, operation: read }];
    expect(
      await runtime.execute(
        plan,
        { id: "mongo-managed-hook", value: "after" },
        context,
      ),
    ).toEqual({ id: "mongo-managed-hook", value: "after" });
    child.hooks[0]!.definition = { ...definition, timing: "before" };
    await expect(
      runtime.execute(plan, { id: "mongo-hook-veto", value: "bad" }, context),
    ).rejects.toThrow();
    expect(
      await database
        .collection("items")
        .countDocuments({ id: "mongo-hook-veto" }),
    ).toBe(0);
    const schema = child.schemas.find((item) => item.id === "#/schemas/Item");
    if (!schema) throw new Error("Missing schema");
    const reaction = {
      id: "#/schemas/Item/hooks/AllInserts",
      schema,
      hook: {
        definition: {
          ...definition,
          timing: "after-commit" as const,
          coverage: "all-writes" as const,
        },
        operation: read,
      },
    };
    const consumer = new MongoChangeReactions(runtime);
    await consumer.initialize(reaction);
    await database
      .collection("items")
      .insertOne({ id: "mongo-direct-hook", value: "direct" });
    await consumer.poll(reaction);
    const queued = await database
      .collection("_dryv_hook_jobs")
      .findOne({ status: "pending" });
    expect(queued?.input).toEqual({ id: "mongo-direct-hook" });
    const digest = createHash("sha256")
      .update(stable(json(read)))
      .digest("hex");
    expect(
      await drainMongoHookJobs(runtime, new Map([[digest, read]]), {
        async resolve() {
          return context;
        },
      }),
    ).toBe(1);
    const updates = structuredClone(reaction);
    updates.id += "Updates";
    updates.hook.definition.event =
      "update" as typeof updates.hook.definition.event;
    await consumer.initialize(updates);
    await database
      .collection("items")
      .replaceOne(
        { id: "mongo-direct-hook" },
        { id: "mongo-direct-hook", value: "replaced" },
      );
    await consumer.poll(updates);
    expect(
      await database
        .collection("_dryv_hook_jobs")
        .countDocuments({ "origin.reaction": updates.id }),
    ).toBe(1);
    await database
      .collection<{ _id: string; status: string }>("_dryv_reactions")
      .updateOne({ _id: updates.id }, { $set: { status: "parked" } });
    await expect(consumer.resume(updates, async () => false)).rejects.toThrow(
      "authorization",
    );
    await consumer.resume(updates, async () => true);
    await consumer.poll(updates);
    expect(
      await database
        .collection("_dryv_hook_jobs")
        .countDocuments({ "origin.reaction": updates.id }),
    ).toBe(1);
    const restarted = new MongoChangeReactions(runtime);
    await restarted.initialize(reaction);
    await restarted.poll(reaction);
    expect(
      await database
        .collection("_dryv_hook_jobs")
        .countDocuments({ "origin.reaction": reaction.id }),
    ).toBe(1);
  },
);

live(
  "MongoDB result caches isolate trusted scopes and are bypassed within transactions",
  async () => {
    const values = new Map<string, string>();
    const scopes = new Map<string, number>();
    let hits = 0,
      invalidations = 0;
    const cache = {
      async get(key: string) {
        hits++;
        return values.get(key) ?? null;
      },
      async set(key: string, value: string) {
        values.set(key, value);
      },
      async version(operation: string) {
        return String(scopes.get(operation) ?? 0);
      },
      async invalidate(operation: string) {
        invalidations++;
        scopes.set(operation, (scopes.get(operation) ?? 0) + 1);
      },
    };
    const cached = new MongoPersistenceRuntime(
      client,
      database,
      "main",
      new Map([["#/schemas/Item", "items"]]),
      new Map(),
      undefined,
      cache,
    );
    const read = plans.ReadItem!;
    expect(
      await cached.execute(read, { id: "mongo-ordered" }, context),
    ).toEqual({ id: "mongo-ordered", value: "first" });
    await cached.execute(read, { id: "mongo-ordered" }, context);
    await cached.execute(
      read,
      { id: "mongo-ordered" },
      { ...context, principal: "another" },
    );
    expect(values.size).toBe(2);
    const before = hits;
    await cached.execute(
      plans.AtomicQuiet!,
      { id: "mongo-cache-transaction", value: "write" },
      context,
    );
    expect(hits).toBe(before);
    expect(invalidations).toBe(1);
  },
);

live(
  "MongoDB query expressions and boolean filters share the authored rule model",
  async () => {
    const plan = structuredClone(plans.ReadItem!);
    if (!plan.read) throw new Error("Missing read");
    plan.cache_seconds = null;
    plan.input_fields = [];
    plan.read.parameters = [];
    plan.read.where = [];
    const literal = {
      kind: "literal",
      operator: "",
      context: "",
      path: [],
      value: "mongo-ordered",
      children: [],
    };
    const field = {
      ...literal,
      kind: "context",
      context: "record",
      path: ["id"],
      value: null,
    };
    const predicate = {
      ...literal,
      kind: "compare",
      operator: "equal",
      value: null,
      children: [field, literal],
    };
    plan.read.rules = [predicate];
    plan.read.select.push({
      name: "matches",
      kind: "expression",
      rule: predicate,
      column: null,
      path: [],
      select: [],
      order: [],
      where: [],
    });
    expect(await runtime.execute(plan, {}, context)).toEqual({
      id: "mongo-ordered",
      value: "first",
      matches: true,
    });
    const { MongoDatabaseObjects } = await import("#runtime/objects.runtime");
    const objects = new MongoDatabaseObjects(runtime),
      view = {
        id: "computed",
        namespace: database.databaseName,
        name: "computed_items",
        materialized: false,
        read: plan,
        dependencies: ["#/schemas/Item"],
      };
    await objects.reconcile(
      { store: "main", backend: "mongodb", views: [view], routines: [] },
      true,
    );
    expect(
      (
        await database
          .collection("computed_items")
          .findOne({ id: "mongo-ordered" })
      )?.matches,
    ).toBe(true);
  },
);

live(
  "MongoDB foundation commands enforce schema/keys and observe index drift",
  async () => {
    const { reconcileMongoCollections } =
      await import("#runtime/objects.runtime");
    const plan = plans.AtomicQuiet!,
      write = plan.atomic?.steps[0]?.operation;
    const schema = write?.schemas.find((item) => item.id === "#/schemas/Item");
    if (!schema) throw new Error("Missing schema");
    const foundation = new MongoPersistenceRuntime(
      client,
      database,
      "main",
      new Map([[schema.id, "validated_items"]]),
    );
    const definition = {
      id: schema.id,
      name: "validated_items",
      schema,
      primary_key: ["id"],
      indexes: [],
    };
    await reconcileMongoCollections(foundation, [definition]);
    await reconcileMongoCollections(foundation, [definition]);
    const collection = database.collection("validated_items");
    await collection.insertOne({ id: "valid", value: "value" });
    await expect(
      collection.insertOne({ id: "valid", value: "duplicate" }),
    ).rejects.toMatchObject({ code: 11000 });
    await expect(
      collection.insertOne({ value: "missing key" }),
    ).rejects.toMatchObject({ code: 121 });
    await expect(
      collection.insertOne({ id: "wrong", value: 123 }),
    ).rejects.toMatchObject({ code: 121 });
    await collection.dropIndex("dryv_primary");
    await expect(
      reconcileMongoCollections(foundation, [definition]),
    ).rejects.toThrow("drift");
  },
);

live(
  "the shared relationship/count query lowers to native aggregation lookups",
  async () => {
    const tree = new MongoPersistenceRuntime(
      client,
      database,
      "main",
      new Map([
        ["#/schemas/Item", "items"],
        ["#/schemas/Child", "children"],
      ]),
    );
    await database.collection("children").insertMany([
      { id: "a", parentId: "mongo-ordered", value: "one" },
      { id: "b", parentId: "mongo-ordered", value: "two" },
    ]);
    const output = await tree.execute(plans.ItemTree!, {}, context);
    if (!Array.isArray(output)) throw new Error("Expected rows");
    const selected = output.find(
      (item) =>
        item !== null &&
        typeof item === "object" &&
        !Array.isArray(item) &&
        item.id === "mongo-ordered",
    );
    expect(selected).toEqual({
      id: "mongo-ordered",
      children: [
        { id: "a", value: "one" },
        { id: "b", value: "two" },
      ],
      count: 2,
    });
  },
);
