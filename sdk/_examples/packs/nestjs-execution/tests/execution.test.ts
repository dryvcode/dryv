import { afterAll, beforeAll, expect, test } from "bun:test";
import { randomUUID } from "node:crypto";
import { DataSource } from "typeorm";
import { RedisClient } from "bun";
import {
  PersistenceRuntime,
  StoreConnections,
} from "#dryv-persistence/persistence.runtime";
import { TypeOrmConnection } from "#dryv-persistence/typeorm-connection";
import {
  transactionValue,
  type TransactionValue,
} from "#dryv-persistence/transaction.runtime";
import { ExecutionCodec } from "#execution/execution.codec";
import { DurableExecution } from "#execution/execution.runtime";
import { ExecutionWorker } from "#execution/execution.worker";
import type {
  ExternalHandler,
  Json,
  Origin,
  PolicyAdapter,
  WorkerOptions,
} from "#execution/execution.types";
import {
  document,
  guardPlan,
  mongoDocument,
  mongoDigest,
  digest,
  planSchema,
  recordSchema,
  sql,
} from "#generated/proof";

const url = process.env.DRYV_EXECUTION_TEST_URL;
const redisUrl = process.env.DRYV_REDIS_TEST_URL;
const live = url && redisUrl ? test : test.skip;
const liveTimeout = Number(
  process.env.DRYV_EXECUTION_PROOF_TIMEOUT_MS ?? 30000,
);
if (!Number.isSafeInteger(liveTimeout) || liveTimeout < 30000)
  throw new Error("Proof timeout must be an integer of at least 30000ms");
const database = "dryv_execution_" + randomUUID().replaceAll("-", "");
const admin = new DataSource({ type: "postgres", url });
const databaseUrl = new URL(url ?? "postgres://unused");
databaseUrl.pathname = "/" + database;
const main = new DataSource({ type: "postgres", url: databaseUrl.toString() });
const control = new DataSource({
  type: "postgres",
  url: databaseUrl.toString(),
});
const redis = new RedisClient(redisUrl ?? "redis://127.0.0.1:1", {
  autoReconnect: false,
});
const codec = new ExecutionCodec(planSchema, recordSchema);
const origin: Origin = {
  principal: "actor",
  attributes: { country: "KE", language: "sw" },
};
const policies: PolicyAdapter = {
  async capture(context) {
    return {
      principal: context.principal,
      attributes: { country: "KE", language: "sw" },
    };
  },
  async restore(value) {
    return {
      principal: value.principal,
      policies: new Map([
        [
          "#/policies/demo.Fresh",
          { value: value.attributes.bad === true ? 123 : "created" },
        ],
      ]),
    };
  },
  async guard() {
    return true;
  },
  async authorizeAction() {
    return "operator";
  },
};
const effects = new Map<string, Json>();
let fail = true;
let rightStarted: () => void = () => {};
let releaseRight: (value: Json) => void = () => {};
let pauseRight = false;
let failRight = false;
const handlers = new Map<string, ExternalHandler>();
for (const name of ["Echo", "Left", "Right", "Fail", "UndoSideEffect"])
  handlers.set("#/operations/" + name, {
    idempotent: true,
    async execute(input, _context, key) {
      if (effects.has(key)) return effects.get(key)!;
      if (name === "Fail" && fail) throw new Error("temporary");
      if (name === "Right" && pauseRight) {
        rightStarted();
        const result = await new Promise<Json>((resolve) => {
          releaseRight = resolve;
        });
        if (failRight) throw new Error("losing branch failure");
        effects.set(key, result);
        return result;
      }
      effects.set(key, input);
      return input;
    },
  });
let runtime: DurableExecution;
let worker: ExecutionWorker;
const options: WorkerOptions = {
  prefix: "dryv-proof:" + randomUUID(),
  group: "proof",
  consumer: "worker-one",
  leaseSeconds: 3,
  heartbeatSeconds: 0.5,
  receiptSeconds: 0.01,
  batchSize: 100,
  pollMilliseconds: 5,
};
function createRuntime(doc = document, hash = digest) {
  const connections = new Map([
    ["main", new TypeOrmConnection(main)],
    ["control", new TypeOrmConnection(control)],
  ]);
  return new DurableExecution(
    codec,
    hash,
    doc,
    connections,
    policies,
    handlers,
    new PersistenceRuntime(new StoreConnections(connections)),
  );
}
async function jobsFor(runId: string) {
  const tokens = await runtime.coordinator.rows(
    runtime.coordinator.connection,
    `SELECT * FROM ${runtime.coordinator.table("tokens")} WHERE ${runtime.coordinator.scope()} AND scope=$1`,
    [runId],
  );
  const jobs = await runtime.coordinator.list(
    "jobs",
    ["pending", "running", "parked", "completed", "cancelled"],
    10000,
  );
  return jobs.filter((job) => {
    const payload = job.payload;
    return (
      payload.kind === "job" &&
      tokens.some((token) => token.id === payload.token)
    );
  });
}
async function result(run: string) {
  const entry = await runtime.coordinator.get("runs", run);
  if (entry?.payload.kind !== "run") throw new Error("Missing run");
  return { ...entry, payload: entry.payload };
}
async function pump(rounds = 8) {
  for (let index = 0; index < rounds; index++) {
    await worker.tick();
  }
}
async function event(value: string, id = randomUUID()) {
  const envelope = {
    kind: "event" as const,
    id,
    event: "#/events/Approved",
    payload: { value },
    origin,
    plan_digest: digest,
    causation: null,
  };
  await runtime.scheduler.intake(envelope);
  return envelope;
}
beforeAll(async () => {
  if (!url || !redisUrl) return;
  await admin.initialize();
  await admin.query(`CREATE DATABASE "${database}"`);
  await main.initialize();
  await control.initialize();
  await main.query(sql.main);
  await control.query(sql.control);
  runtime = createRuntime();
  await runtime.register();
  worker = new ExecutionWorker(
    runtime,
    {
      async command(args) {
        const result: unknown = await redis.send(args[0]!, args.slice(1));
        return result;
      },
    },
    options,
  );
  await worker.setup();
});
afterAll(async () => {
  redis.close();
  if (main.isInitialized) await main.destroy();
  if (control.isInitialized) await control.destroy();
  if (admin.isInitialized) {
    try {
      await admin.query(`DROP DATABASE "${database}" WITH (FORCE)`);
    } finally {
      await admin.destroy();
    }
  }
});

live(
  "mutations, typed payload validation, outbox and receipts share one transaction",
  async () => {
    const key = await runtime.submit(
      "#/operations/Create",
      { id: "one", value: "first" },
      origin,
    );
    await worker.executeJob(key);
    const job = await runtime.coordinator.get("jobs", key);
    expect(job?.status).toBe("completed");
    expect(
      (
        await main.query("SELECT value FROM business.items WHERE id=$1", [
          "one",
        ])
      )[0]?.value,
    ).toBe("first");
    await worker.executeJob(key);
    expect(
      (await main.query("SELECT count(*)::int AS count FROM business.items"))[0]
        ?.count,
    ).toBe(1);
    await expect(
      runtime.submit(
        "#/operations/Create",
        { id: "one", value: "different" },
        origin,
      ),
    ).rejects.toThrow("conflicts");
    const bad = await runtime.submit(
      "#/operations/Create",
      { id: "bad", value: "bad" },
      { ...origin, attributes: { ...origin.attributes, bad: true } },
    );
    await worker.executeJob(bad);
    expect((await runtime.coordinator.get("jobs", bad))?.status).toBe("parked");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='bad'",
        )
      )[0]?.count,
    ).toBe(0);
    await pump();
    const events = await runtime.coordinator.list("inbox", ["completed"], 100);
    expect(
      events.some(
        (item) =>
          item.payload.kind === "event" &&
          item.payload.event === "#/events/Created",
      ),
    ).toBe(true);
  },
  liveTimeout,
);
live(
  "Redis loss after publish, duplicate delivery and pending recovery preserve effects",
  async () => {
    const key = await runtime.submit(
      "#/operations/Echo",
      { value: "redis" },
      origin,
    );
    await worker.relayOnce();
    await redis.send("DEL", [worker.stream("commands")]);
    await worker.setup();
    await new Promise((resolve) => setTimeout(resolve, 20));
    await pump();
    expect((await runtime.coordinator.get("jobs", key))?.status).toBe(
      "completed",
    );
    expect(effects.get(key)).toEqual({ value: "redis" });
    const eventId = randomUUID();
    const envelope = await event("duplicate", eventId);
    await runtime.scheduler.intake(envelope);
    expect(
      (await runtime.coordinator.list("inbox", ["completed"], 1000)).filter(
        (entry) => entry.id === eventId,
      ),
    ).toHaveLength(1);
  },
  liveTimeout,
);
live(
  "durable nested workflows and all joins preserve branch outputs",
  async () => {
    const nested = await runtime.scheduler.start(
      "#/workflows/Nested",
      [{ value: "nested" }],
      origin,
    );
    await pump();
    expect((await result(nested)).payload.outputs).toEqual([
      { value: "nested" },
    ]);
    const all = await runtime.scheduler.start(
      "#/workflows/All",
      [{ value: "all" }],
      origin,
    );
    const jobs = await jobsFor(all);
    expect(jobs).toHaveLength(2);
    await worker.executeJob(jobs[0]!.id);
    expect((await result(all)).status).toBe("running");
    await worker.executeJob(jobs[1]!.id);
    expect((await result(all)).payload.outputs).toEqual([{ value: "all" }]);
  },
  liveTimeout,
);
live(
  "first-success joins stop future losers and fence running loser completions",
  async () => {
    const race = await runtime.scheduler.start(
      "#/workflows/Race",
      [{ value: "race" }],
      origin,
    );
    const jobs = await jobsFor(race);
    const left = jobs.find(
      (job) =>
        job.payload.kind === "job" && job.payload.target.endsWith("/Left"),
    )!;
    const right = jobs.find(
      (job) =>
        job.payload.kind === "job" && job.payload.target.endsWith("/Right"),
    )!;
    await worker.executeJob(left.id);
    await worker.executeJob(right.id);
    expect((await result(race)).status).toBe("completed");
    expect(effects.has(right.id)).toBe(false);
    const inflight = await runtime.scheduler.start(
      "#/workflows/Race",
      [{ value: "inflight" }],
      origin,
    );
    const second = await jobsFor(inflight);
    const fast = second.find(
      (job) =>
        job.payload.kind === "job" && job.payload.target.endsWith("/Left"),
    )!;
    const slow = second.find(
      (job) =>
        job.payload.kind === "job" && job.payload.target.endsWith("/Right"),
    )!;
    pauseRight = true;
    const started = new Promise<void>((resolve) => {
      rightStarted = resolve;
    });
    const running = worker.executeJob(slow.id);
    await started;
    await worker.executeJob(fast.id);
    releaseRight({ value: "loser finished" });
    await running;
    pauseRight = false;
    expect((await result(inflight)).payload.outputs).toEqual([
      { value: "inflight" },
    ]);
    expect(effects.get(slow.id)).toEqual({ value: "loser finished" });
  },
  liveTimeout,
);
live(
  "typed correlation buffers early events, resumes multiple matching runs and isolates keys",
  async () => {
    const early = await runtime.scheduler.start(
      "#/workflows/EarlyWait",
      [{ value: "early" }],
      origin,
    );
    await event("early");
    for (const job of await jobsFor(early)) await worker.executeJob(job.id);
    await runtime.scheduler.reconcile();
    expect((await result(early)).status).toBe("completed");
    const a = await runtime.scheduler.start(
      "#/workflows/Wait",
      [{ value: "same" }],
      origin,
    );
    const b = await runtime.scheduler.start(
      "#/workflows/Wait",
      [{ value: "same" }],
      origin,
    );
    const different = await runtime.scheduler.start(
      "#/workflows/Wait",
      [{ value: "other" }],
      origin,
    );
    await event("same");
    expect((await result(a)).status).toBe("completed");
    expect((await result(b)).status).toBe("completed");
    expect((await result(different)).status).toBe("running");
  },
  liveTimeout,
);
live(
  "retries park exhausted jobs and require authorized recorded operator actions",
  async () => {
    const id = await runtime.submit(
      "#/operations/Fail",
      { value: "retry" },
      origin,
    );
    await worker.executeJob(id);
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe("pending");
    await worker.executeJob(id);
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe("parked");
    fail = false;
    await runtime.action("retry", id, "Dependency repaired");
    await worker.executeJob(id);
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe(
      "completed",
    );
    expect(
      (await runtime.coordinator.list("actions", ["completed"], 100)).some(
        (entry) =>
          entry.payload.kind === "action" && entry.payload.target === id,
      ),
    ).toBe(true);
  },
  liveTimeout,
);
live(
  "expired leases are reclaimed, stale completions cannot advance cancelled work",
  async () => {
    const id = await runtime.submit(
      "#/operations/Echo",
      { value: "lease" },
      origin,
    );
    const claimed = await runtime.coordinator.claim("jobs", id, 3);
    expect(claimed?.lease).not.toBeNull();
    await control.query(
      `UPDATE execution_control.jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE application='Proof' AND id=$1`,
      [id],
    );
    await worker.executeJob(id);
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe(
      "completed",
    );
    expect(await runtime.coordinator.save("jobs", claimed!)).toBe(false);
    const wait = await runtime.scheduler.start(
      "#/workflows/Wait",
      [{ value: "cancel" }],
      origin,
    );
    await runtime.action("cancel", wait, "No longer required");
    await event("cancel");
    expect((await result(wait)).status).toBe("cancelled");
  },
  liveTimeout,
);

live(
  "participant commit survives a coordinator crash and a regenerated current plan",
  async () => {
    const id = await runtime.submit(
      "#/operations/Create",
      { id: "crash", value: "committed" },
      origin,
    );
    const claimed = await runtime.coordinator.claim("jobs", id, 3);
    if (claimed?.payload.kind !== "job") throw new Error("Missing claim");
    await runtime.perform(
      { ...claimed, payload: claimed.payload },
      new AbortController().signal,
    );
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe("running");
    const nextDocument = document.replace('"backoff":0', '"backoff":1');
    expect(nextDocument).not.toBe(document);
    // Old work must retain its exact plan when retry policy changes in a later generation.
    const { createHash } = await import("node:crypto");
    const nextDigest = createHash("sha256").update(nextDocument).digest("hex");
    const restarted = createRuntime(nextDocument, nextDigest);
    await restarted.register();
    restarted.plans.delete(digest);
    expect((await restarted.plan(digest)).application).toBe("Proof");
    await control.query(
      `UPDATE execution_control.jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE application='Proof' AND id=$1`,
      [id],
    );
    const recovering = new ExecutionWorker(restarted, worker.redis, {
      ...options,
      consumer: "restarted",
    });
    await recovering.executeJob(id);
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe(
      "completed",
    );
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='crash'",
        )
      )[0]?.count,
    ).toBe(1);
  },
  liveTimeout,
);
live(
  "deadline timeout parks nested work and an authorized retry restores it",
  async () => {
    const id = await runtime.scheduler.start(
      "#/workflows/Wait",
      [{ value: "timeout" }],
      origin,
    );
    await control.query(
      `UPDATE execution_control.waits SET payload=jsonb_set(payload,'{timeout_at}',to_jsonb((clock_timestamp()-interval '1 second')::text)) WHERE application='Proof' AND scope=$1`,
      [id],
    );
    await runtime.scheduler.reconcile();
    expect((await result(id)).status).toBe("parked");
    await runtime.action("retry", id, "Allow more time");
    await event("timeout");
    expect((await result(id)).status).toBe("completed");
  },
  liveTimeout,
);
live(
  "malformed transport is quarantined and operator denial prevents changes",
  async () => {
    await redis.send("XADD", [
      worker.stream("events"),
      "*",
      "body",
      '{"invalid":true}',
    ]);
    await worker.consumeOnce("events");
    expect(
      (await runtime.coordinator.list("inbox", ["parked"], 100)).some(
        (entry) => entry.payload.kind === "poison",
      ),
    ).toBe(true);
    const id = await runtime.scheduler.start(
      "#/workflows/Wait",
      [{ value: "deny" }],
      origin,
    );
    const denied = new DurableExecution(
      codec,
      digest,
      document,
      new Map([
        ["main", new TypeOrmConnection(main)],
        ["control", new TypeOrmConnection(control)],
      ]),
      {
        ...policies,
        async authorizeAction() {
          throw new Error("denied");
        },
      },
      handlers,
      runtime.persistence,
    );
    await expect(denied.action("cancel", id, "Unauthorized")).rejects.toThrow(
      "denied",
    );
    expect((await result(id)).status).toBe("running");
  },
  liveTimeout,
);

live(
  "abandoned Redis pending commands recover without losing the durable job",
  async () => {
    const id = await runtime.submit(
      "#/operations/Echo",
      { value: "pending" },
      origin,
    );
    await worker.relayOnce();
    const raw: unknown = await redis.send("XREADGROUP", [
      "GROUP",
      options.group,
      "abandoned",
      "COUNT",
      "1000",
      "STREAMS",
      worker.stream("commands"),
      ">",
    ]);
    let entries: unknown;
    if (Array.isArray(raw)) entries = raw[0]?.[1];
    else if (raw !== null && typeof raw === "object")
      entries = Reflect.get(raw, worker.stream("commands"));
    if (!Array.isArray(entries) || !entries.length)
      throw new Error("Missing pending stream entries");
    const ids = entries.map((entry: unknown) => {
      if (!Array.isArray(entry) || typeof entry[0] !== "string")
        throw new Error("Invalid pending entry");
      return entry[0];
    });
    await redis.send("XCLAIM", [
      worker.stream("commands"),
      options.group,
      "abandoned",
      "0",
      ...ids,
      "IDLE",
      "4000",
    ]);
    await worker.consumeOnce("commands");
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe(
      "completed",
    );
  },
  liveTimeout,
);
live(
  "concurrent race completions serialize one continuation",
  async () => {
    const id = await runtime.scheduler.start(
      "#/workflows/Race",
      [{ value: "concurrent" }],
      origin,
    );
    const jobs = await jobsFor(id);
    const second = new ExecutionWorker(runtime, worker.redis, {
      ...options,
      consumer: "worker-two",
    });
    await Promise.all([
      worker.executeJob(jobs[0]!.id),
      second.executeJob(jobs[1]!.id),
    ]);
    expect((await result(id)).payload.outputs).toEqual([
      { value: "concurrent" },
    ]);
    const joined = await runtime.coordinator.rows(
      runtime.coordinator.connection,
      `SELECT * FROM ${runtime.coordinator.table("tokens")} WHERE ${runtime.coordinator.scope()} AND scope=$1 AND target='join'`,
      [id],
    );
    expect(
      joined.filter(
        (entry) =>
          entry.payload.kind === "token" && entry.payload.frames.length === 0,
      ),
    ).toHaveLength(1);
  },
  liveTimeout,
);

live(
  "a failed in-flight loser cannot park a completed winner",
  async () => {
    const id = await runtime.scheduler.start(
      "#/workflows/Race",
      [{ value: "winner" }],
      origin,
    );
    const jobs = await jobsFor(id);
    const fast = jobs.find(
      (entry) =>
        entry.payload.kind === "job" && entry.payload.target.endsWith("/Left"),
    )!;
    const slow = jobs.find(
      (entry) =>
        entry.payload.kind === "job" && entry.payload.target.endsWith("/Right"),
    )!;
    pauseRight = true;
    failRight = true;
    try {
      const started = new Promise<void>((resolve) => {
        rightStarted = resolve;
      });
      const running = worker.executeJob(slow.id);
      await started;
      await worker.executeJob(fast.id);
      releaseRight({ value: "failed" });
      await running;
      expect((await result(id)).status).toBe("completed");
    } finally {
      pauseRight = false;
      failRight = false;
    }
  },
  liveTimeout,
);
live(
  "crashed external attempts exhaust the durable retry budget",
  async () => {
    const id = await runtime.submit(
      "#/operations/Echo",
      { value: "crash budget" },
      origin,
    );
    await control.query(
      `UPDATE execution_control.jobs SET payload=jsonb_set(payload,'{attempts}','2'::jsonb),status='running',lease='dead',lease_until=clock_timestamp()-interval '1 second' WHERE application='Proof' AND id=$1`,
      [id],
    );
    await worker.executeJob(id);
    expect((await runtime.coordinator.get("jobs", id))?.status).toBe("parked");
    expect(effects.has(id)).toBe(false);
  },
  liveTimeout,
);
live(
  "invalid canonical event payload parks without hiding transport outages",
  async () => {
    const envelope = {
      kind: "event" as const,
      id: randomUUID(),
      event: "#/events/Approved",
      payload: { value: 123 },
      origin,
      plan_digest: digest,
      causation: null,
    };
    await redis.send("XADD", [
      worker.stream("events"),
      "*",
      "body",
      JSON.stringify({
        record: { kind: "outbox", topic: "events", message: envelope },
      }),
    ]);
    // Recovery batches can precede a fresh message when leases expire under load.
    for (let attempt = 0; attempt < 20; attempt++) {
      await worker.consumeOnce("events");
      if (await runtime.coordinator.get("inbox", envelope.id)) break;
    }
    expect((await runtime.coordinator.get("inbox", envelope.id))?.status).toBe(
      "parked",
    );
  },
  liveTimeout,
);

test("JSON number validation rejects non-finite execution values", () => {
  expect(() => codec.value({ type: "number" }, Infinity)).toThrow();
  expect(() => codec.value({ type: "number" }, NaN)).toThrow();
});
live(
  "conflicting event identity preserves the original and quarantines the rejected delivery",
  async () => {
    const original = await event("original");
    const changed = { ...original, payload: { value: "different" } };
    await redis.send("XADD", [
      worker.stream("events"),
      "*",
      "body",
      JSON.stringify({
        record: { kind: "outbox", topic: "events", message: changed },
      }),
    ]);
    await worker.consumeOnce("events");
    const stored = await runtime.coordinator.get("inbox", original.id);
    expect(stored?.payload.kind === "event" && stored.payload.payload).toEqual({
      value: "original",
    });
    expect(
      (await runtime.coordinator.list("inbox", ["parked"], 100)).some(
        (entry) =>
          entry.payload.kind === "poison" &&
          entry.payload.error === "event_contract_conflict",
      ),
    ).toBe(true);
  },
  liveTimeout,
);

live(
  "transactional queries order writes and reads on one connection, including nested units",
  async () => {
    for (const target of ["Atomic", "AtomicNested"]) {
      const id = "tx-" + target;
      const job = await runtime.submit(
        "#/operations/" + target,
        { id, value: target },
        origin,
      );
      await worker.executeJob(job);
      const stored = await runtime.coordinator.get("jobs", job);
      expect(stored?.status).toBe("completed");
      expect(stored?.payload.kind === "job" && stored.payload.result).toEqual({
        id,
        value: target,
      });
    }
  },
  liveTimeout,
);
live(
  "unhandled transaction failure rolls back rows, child outboxes and receipts",
  async () => {
    const outboxBefore = (
      await main.query(
        "SELECT count(*)::int AS count FROM execution_main.outbox WHERE application='Proof'",
      )
    )[0]?.count;
    const job = await runtime.submit(
      "#/operations/AtomicRollback",
      { id: "tx-rollback", value: "discard" },
      origin,
    );
    await worker.executeJob(job);
    const stored = await runtime.coordinator.get("jobs", job);
    expect(stored?.status).toBe("parked");
    expect(stored?.payload.kind === "job" && stored.payload.attempts).toBe(1);
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='tx-rollback'",
        )
      )[0]?.count,
    ).toBe(0);
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM execution_main.receipts WHERE application='Proof' AND id=$1",
          [job],
        )
      )[0]?.count,
    ).toBe(0);
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM execution_main.outbox WHERE application='Proof' ",
        )
      )[0]?.count,
    ).toBe(outboxBefore);
  },
  liveTimeout,
);
live(
  "savepoint recovery discards scoped rows and events while committing the parent",
  async () => {
    const outboxBefore = (
      await main.query(
        "SELECT count(*)::int AS count FROM execution_main.outbox WHERE application='Proof'",
      )
    )[0]?.count;
    const job = await runtime.submit(
      "#/operations/AtomicSavepoint",
      { id: "tx-savepoint", value: "savepoint" },
      origin,
    );
    await worker.executeJob(job);
    expect((await runtime.coordinator.get("jobs", job))?.status).toBe(
      "completed",
    );
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='temporary-savepoint'",
        )
      )[0]?.count,
    ).toBe(0);
    expect(
      (
        await main.query(
          "SELECT value FROM business.items WHERE id='tx-savepoint'",
        )
      )[0]?.value,
    ).toBe("savepoint");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM execution_main.outbox WHERE application='Proof'",
        )
      )[0]?.count,
    ).toBe(outboxBefore + 1);
  },
  liveTimeout,
);
live(
  "optional compensation reverses committed units and reports missing handlers",
  async () => {
    for (const [flow, status] of [
      ["Compensate", "compensated"],
      ["Partial", "partially-compensated"],
      ["ParkDefault", "parked"],
    ] as const) {
      const id = "undo-" + flow;
      const run = await runtime.scheduler.start(
        "#/workflows/" + flow,
        [{ id, value: flow }, { id }],
        origin,
      );
      await pump(12);
      expect((await result(run)).status).toBe(status);
      expect(
        (
          await main.query(
            "SELECT count(*)::int AS count FROM business.items WHERE id=$1",
            [id],
          )
        )[0]?.count,
      ).toBe(flow === "Compensate" ? 0 : 1);
    }
  },
  liveTimeout,
);
live(
  "authorized cancellation can compensate a committed step before its successor runs",
  async () => {
    const id = "undo-cancel";
    const run = await runtime.scheduler.start(
      "#/workflows/Compensate",
      [{ id, value: "cancel" }, { id }],
      origin,
    );
    const first = (await jobsFor(run))[0]!;
    await worker.executeJob(first.id);
    await runtime.action("cancel", run, "Cancel and undo");
    await pump(8);
    expect((await result(run)).status).toBe("compensated");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id=$1",
          [id],
        )
      )[0]?.count,
    ).toBe(0);
  },
  liveTimeout,
);

live(
  "synchronous serializable units retry SQLSTATE conflicts as a whole and invalidate only after commit",
  async () => {
    await main.query(
      `CREATE SEQUENCE business.tx_retry_sequence; CREATE FUNCTION business.tx_retry() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.id='tx-sync-retry' AND nextval('business.tx_retry_sequence')=1 THEN RAISE EXCEPTION 'retry' USING ERRCODE='40001'; END IF; RETURN NEW; END $$; CREATE TRIGGER tx_retry BEFORE INSERT ON business.items FOR EACH ROW EXECUTE FUNCTION business.tx_retry()`,
    );
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/AtomicQuiet"
    ]!.persistence!;
    const invalidations: string[] = [];
    let reads = 0;
    const base = new PersistenceRuntime(runtime.persistence.connection, {
      async get() {
        reads++;
        return null;
      },
      async set() {},
      async version() {
        return "0";
      },
      async invalidate(value) {
        invalidations.push(value);
      },
    });
    try {
      expect(
        await base.execute(
          plan,
          { id: "tx-sync-retry", value: "retry" },
          await policies.restore(origin, plan.operation),
        ),
      ).toEqual({ id: "tx-sync-retry", value: "retry" });
      expect(
        (
          await main.query(
            "SELECT last_value::int FROM business.tx_retry_sequence",
          )
        )[0]?.last_value,
      ).toBe(2);
      expect(invalidations).toEqual(["#/operations/ReadItem"]);
      expect(reads).toBe(0);
    } finally {
      await main.query(
        "DROP TRIGGER tx_retry ON business.items; DROP FUNCTION business.tx_retry(); DROP SEQUENCE business.tx_retry_sequence",
      );
    }
  },
  liveTimeout,
);
live(
  "concurrent serializable transaction programs resolve real read/write conflicts without duplicates",
  async () => {
    await main.query(
      `CREATE SEQUENCE business.tx_concurrency_sequence; CREATE FUNCTION business.tx_concurrency() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.id LIKE 'tx-concurrent-%' THEN PERFORM nextval('business.tx_concurrency_sequence'); PERFORM count(*) FROM business.items; PERFORM pg_sleep(0.1); END IF; RETURN NEW; END $$; CREATE TRIGGER tx_concurrency BEFORE INSERT ON business.items FOR EACH ROW EXECUTE FUNCTION business.tx_concurrency()`,
    );
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/AtomicQuiet"
    ]!.persistence!;
    try {
      await Promise.all(
        ["a", "b"].map(async (suffix) =>
          runtime.persistence.execute(
            plan,
            { id: "tx-concurrent-" + suffix, value: suffix },
            await policies.restore(origin, plan.operation),
          ),
        ),
      );
      expect(
        (
          await main.query(
            "SELECT count(*)::int AS count FROM business.items WHERE id LIKE 'tx-concurrent-%'",
          )
        )[0]?.count,
      ).toBe(2);
      expect(
        (
          await main.query(
            "SELECT last_value::int FROM business.tx_concurrency_sequence",
          )
        )[0]?.last_value,
      ).toBeGreaterThan(2);
    } finally {
      await main.query(
        "DROP TRIGGER tx_concurrency ON business.items; DROP FUNCTION business.tx_concurrency(); DROP SEQUENCE business.tx_concurrency_sequence",
      );
    }
  },
  liveTimeout,
);
live(
  "failed compensation parks and authorized retry resumes undo without replaying forward work",
  async () => {
    const id = "undo-retry";
    await main.query(
      `CREATE FUNCTION business.reject_undo() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF OLD.id='undo-retry' THEN RAISE EXCEPTION 'undo unavailable'; END IF; RETURN OLD; END $$; CREATE TRIGGER reject_undo BEFORE DELETE ON business.items FOR EACH ROW EXECUTE FUNCTION business.reject_undo()`,
    );
    const run = await runtime.scheduler.start(
      "#/workflows/Compensate",
      [{ id, value: "retry undo" }, { id }],
      origin,
    );
    await pump(12);
    const recovery = (
      await runtime.coordinator.list("recoveries", ["parked"], 100)
    ).find(
      (entry) => entry.payload.kind === "recovery" && entry.payload.run === run,
    );
    expect(recovery?.payload.kind).toBe("recovery");
    await main.query(
      "DROP TRIGGER reject_undo ON business.items; DROP FUNCTION business.reject_undo()",
    );
    if (recovery?.payload.kind !== "recovery" || !recovery.payload.pending_job)
      throw new Error("Missing parked undo");
    await runtime.action(
      "retry",
      recovery.payload.pending_job,
      "Undo target repaired",
    );
    await pump(8);
    expect((await result(run)).status).toBe("compensated");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id=$1",
          [id],
        )
      )[0]?.count,
    ).toBe(0);
  },
  liveTimeout,
);
live(
  "race-loss compensation waits for an in-flight loser while preserving the winner result",
  async () => {
    const before = effects.size;
    const run = await runtime.scheduler.start(
      "#/workflows/RaceComp",
      [{ value: "cleanup" }],
      origin,
    );
    const jobs = await jobsFor(run);
    const fast = jobs.find(
      (entry) =>
        entry.payload.kind === "job" && entry.payload.target.endsWith("/Left"),
    )!;
    const slow = jobs.find(
      (entry) =>
        entry.payload.kind === "job" && entry.payload.target.endsWith("/Right"),
    )!;
    pauseRight = true;
    try {
      const started = new Promise<void>((resolve) => {
        rightStarted = resolve;
      });
      const running = worker.executeJob(slow.id);
      await started;
      await worker.executeJob(fast.id);
      expect((await result(run)).status).toBe("completed");
      await runtime.scheduler.reconcile();
      releaseRight({ value: "loser effect" });
      await running;
      await pump(8);
      const recovery = (
        await runtime.coordinator.list("recoveries", ["completed"], 100)
      ).find(
        (entry) =>
          entry.payload.kind === "recovery" && entry.payload.run === run,
      );
      expect(
        recovery?.payload.kind === "recovery" && recovery.payload.done.length,
      ).toBe(1);
      expect((await result(run)).payload.outputs).toEqual([
        { value: "cleanup" },
      ]);
      expect(effects.size).toBeGreaterThan(before + 2);
    } finally {
      pauseRight = false;
    }
  },
  liveTimeout,
);

live(
  "named evaluations and conditional SQL branches execute only the selected scope",
  async () => {
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/AtomicBranches"
    ]!.persistence!;
    expect(
      await runtime.persistence.execute(
        plan,
        { id: "tx-branches", value: "branch" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-branches", value: "branch" });
  },
  liveTimeout,
);
live(
  "read-only transaction queries work synchronously and in durable workflows without business writes",
  async () => {
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/AtomicReadOnly"
    ]!.persistence!;
    const before = (
      await main.query("SELECT count(*)::int AS count FROM business.items")
    )[0]?.count;
    expect(
      await runtime.persistence.execute(
        plan,
        { id: "tx-branches" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-branches", value: "branch" });
    const job = await runtime.submit(
      "#/operations/AtomicReadOnly",
      { id: "tx-branches" },
      origin,
    );
    await worker.executeJob(job);
    expect((await runtime.coordinator.get("jobs", job))?.status).toBe(
      "completed",
    );
    expect(
      (await main.query("SELECT count(*)::int AS count FROM business.items"))[0]
        ?.count,
    ).toBe(before);
  },
  liveTimeout,
);

live(
  "compensation recovers a committed transactional unit after its coordinator checkpoint was lost",
  async () => {
    const id = "undo-crashed-unit";
    const run = await runtime.scheduler.start(
      "#/workflows/Compensate",
      [{ id, value: "committed" }, { id }],
      origin,
    );
    const first = (await jobsFor(run))[0]!;
    const claim = await runtime.coordinator.claim("jobs", first.id, 3);
    if (claim?.payload.kind !== "job") throw new Error("Missing claim");
    await runtime.perform(
      { ...claim, payload: claim.payload },
      new AbortController().signal,
    );
    await runtime.action("cancel", run, "Undo after worker crash");
    await control.query(
      `UPDATE execution_control.jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE application='Proof' AND id=$1`,
      [first.id],
    );
    await pump(8);
    expect((await result(run)).status).toBe("compensated");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id=$1",
          [id],
        )
      )[0]?.count,
    ).toBe(0);
    expect(
      (
        await main.query(
          "SELECT status FROM execution_main.receipts WHERE application='Proof' AND id=$1",
          [first.id],
        )
      )[0]?.status,
    ).toBe("completed");
  },
  liveTimeout,
);
live(
  "nested recovery does not compensate an already undone child effect twice",
  async () => {
    const id = "undo-nested";
    const run = await runtime.scheduler.start(
      "#/workflows/NestedCompensation",
      [{ id, value: "nested undo" }, { id }],
      origin,
    );
    await pump(18);
    expect((await result(run)).status).toBe("compensated");
    expect(
      (
        await control.query(
          "SELECT count(*)::int AS count FROM execution_control.jobs WHERE application='Proof' AND status='completed' AND payload->>'target'='#/operations/UndoCreate' AND payload->'input'->>'id'=$1",
          [id],
        )
      )[0]?.count,
    ).toBe(1);
  },
  liveTimeout,
);

live(
  "overlapping race and failure recovery claim each compensation once",
  async () => {
    const run = await runtime.scheduler.start(
      "#/workflows/RaceThenFail",
      [{ id: "overlap", value: "overlap" }, { value: "overlap" }],
      origin,
    );
    const jobs = await jobsFor(run);
    const fast = jobs.find(
      (entry) =>
        entry.payload.kind === "job" && entry.payload.target.endsWith("/Left"),
    )!;
    const slow = jobs.find(
      (entry) =>
        entry.payload.kind === "job" && entry.payload.target.endsWith("/Right"),
    )!;
    pauseRight = true;
    try {
      const started = new Promise<void>((resolve) => {
        rightStarted = resolve;
      });
      const running = worker.executeJob(slow.id);
      await started;
      await worker.executeJob(fast.id);
      const reject = (await jobsFor(run)).find(
        (entry) =>
          entry.payload.kind === "job" &&
          entry.payload.target.endsWith("/AtomicRollback"),
      )!;
      await worker.executeJob(reject.id);
      await runtime.scheduler.reconcile();
      releaseRight({ value: "overlap" });
      await running;
      await pump(14);
      expect((await result(run)).status).toBe("compensated");
      expect(
        (
          await control.query(
            "SELECT count(*)::int AS count FROM execution_control.jobs WHERE application='Proof' AND status='completed' AND payload->>'target'='#/operations/UndoSideEffect' AND payload->'input'->>'value'='overlap'",
          )
        )[0]?.count,
      ).toBe(2);
    } finally {
      pauseRight = false;
    }
  },
  liveTimeout,
);

live(
  "unknown external outcomes block undo until authorized stable-key reconciliation",
  async () => {
    const run = await runtime.scheduler.start(
      "#/workflows/ExternalComp",
      [{ value: "unknown" }],
      origin,
    );
    const first = (await jobsFor(run))[0]!;
    const claim = await runtime.coordinator.claim("jobs", first.id, 3);
    if (claim?.payload.kind !== "job")
      throw new Error("Missing external claim");
    await handlers
      .get("#/operations/Echo")!
      .execute(
        claim.payload.input,
        await policies.restore(origin, claim.payload.target),
        claim.id,
        new AbortController().signal,
      );
    await runtime.action("cancel", run, "Recover unknown external work");
    await control.query(
      `UPDATE execution_control.jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE application='Proof' AND id=$1`,
      [claim.id],
    );
    await runtime.scheduler.reconcile();
    const recovery = (
      await runtime.coordinator.list("recoveries", ["parked"], 100)
    ).find(
      (entry) => entry.payload.kind === "recovery" && entry.payload.run === run,
    );
    expect(
      recovery?.payload.kind === "recovery" && recovery.payload.error,
    ).toBe("unknown_effect_outcome");
    if (!recovery) throw new Error("Missing blocked recovery");
    await runtime.action("retry", recovery.id, "Recheck outcome");
    await runtime.scheduler.reconcile();
    expect(
      (await runtime.coordinator.get("recoveries", recovery.id))?.status,
    ).toBe("parked");
    await runtime.action(
      "retry",
      claim.id,
      "Reconcile using the original idempotency key",
    );
    await worker.executeJob(claim.id);
    await pump(8);
    expect((await result(run)).status).toBe("compensated");
    expect(effects.get(claim.id)).toEqual({ value: "unknown" });
    expect(
      (
        await control.query(
          "SELECT count(*)::int AS count FROM execution_control.waits WHERE application='Proof' AND scope=$1",
          [run],
        )
      )[0]?.count,
    ).toBe(0);
  },
  liveTimeout,
);
live(
  "undo execution restores fresh authorization rather than reusing forward grants",
  async () => {
    const run = await runtime.scheduler.start(
      "#/workflows/ExternalComp",
      [{ value: "undo authorization" }],
      origin,
    );
    await worker.executeJob((await jobsFor(run))[0]!.id);
    await runtime.action("cancel", run, "Undo with current policies");
    const restore = policies.restore;
    try {
      policies.restore = async (value, operation) => {
        if (operation === "#/operations/UndoSideEffect")
          throw new Error("permission revoked");
        return restore(value, operation);
      };
      await pump(7);
      const recovery = (
        await runtime.coordinator.list("recoveries", ["parked"], 100)
      ).find(
        (entry) =>
          entry.payload.kind === "recovery" && entry.payload.run === run,
      );
      expect(
        recovery?.payload.kind === "recovery" && recovery.payload.error,
      ).toBe("compensation_failed");
      if (
        recovery?.payload.kind !== "recovery" ||
        !recovery.payload.pending_job
      )
        throw new Error("Missing authorization failure");
      policies.restore = restore;
      await runtime.action(
        "retry",
        recovery.payload.pending_job,
        "Permission restored",
      );
      await pump(6);
      expect((await result(run)).status).toBe("compensated");
    } finally {
      policies.restore = restore;
    }
  },
  liveTimeout,
);

live(
  "unmapped uniqueness errors park without consuming the concurrency retry budget",
  async () => {
    const id = await runtime.submit(
      "#/operations/AtomicUnmapped",
      { id: "tx-branches", value: "duplicate" },
      origin,
    );
    await worker.executeJob(id);
    const job = await runtime.coordinator.get("jobs", id);
    expect(job?.status).toBe("parked");
    expect(job?.payload.kind === "job" && job.payload.attempts).toBe(1);
  },
  liveTimeout,
);

test("optional transaction fields remain absent while required root bindings fail", () => {
  const leaf: TransactionValue = {
    kind: "input",
    path: ["note"],
    step: null,
    policy: null,
    name: null,
    value: null,
    fields: {},
  };
  const binding: TransactionValue = {
    ...leaf,
    kind: "object",
    path: [],
    fields: { note: leaf },
  };
  const context = { principal: "actor", policies: new Map() };
  expect(transactionValue(binding, {}, new Map(), context)).toEqual({});
  expect(
    transactionValue(binding, { note: "present" }, new Map(), context),
  ).toEqual({ note: "present" });
  expect(() => transactionValue(leaf, {}, new Map(), context)).toThrow(
    "unavailable",
  );
});

live(
  "output validation failure rolls back SQL and suppresses invalidation",
  async () => {
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/AtomicQuiet"
    ]!.persistence!;
    if (!plan.atomic) throw new Error("Expected transaction plan");
    const invalidations: string[] = [];
    const base = new PersistenceRuntime(runtime.persistence.connection, {
      async get() {
        return null;
      },
      async set() {},
      async version() {
        return "0";
      },
      async invalidate(value) {
        invalidations.push(value);
      },
    });
    await expect(
      base.execute(
        { ...plan, atomic: { ...plan.atomic, output_schema: { not: {} } } },
        { id: "tx-invalid-output", value: "rollback" },
        await policies.restore(origin, plan.operation),
      ),
    ).rejects.toThrow("violates");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='tx-invalid-output'",
        )
      )[0]?.count,
    ).toBe(0);
    expect(invalidations).toEqual([]);
  },
  liveTimeout,
);

live(
  "concurrent database deadlocks retry the complete outer transaction",
  async () => {
    await main.query(`CREATE SEQUENCE business.tx_deadlock_sequence;
    CREATE FUNCTION business.tx_deadlock() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.id LIKE 'tx-deadlock-%' THEN
        PERFORM nextval('business.tx_deadlock_sequence');
        PERFORM pg_advisory_xact_lock(CASE WHEN NEW.id='tx-deadlock-a' THEN 901 ELSE 902 END);
        PERFORM pg_sleep(0.15);
        PERFORM pg_advisory_xact_lock(CASE WHEN NEW.id='tx-deadlock-a' THEN 902 ELSE 901 END);
      END IF; RETURN NEW; END $$;
    CREATE TRIGGER tx_deadlock BEFORE INSERT ON business.items FOR EACH ROW EXECUTE FUNCTION business.tx_deadlock()`);
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/AtomicQuiet"
    ]!.persistence!;
    try {
      await Promise.all(
        ["a", "b"].map(async (suffix) =>
          runtime.persistence.execute(
            plan,
            { id: "tx-deadlock-" + suffix, value: suffix },
            await policies.restore(origin, plan.operation),
          ),
        ),
      );
      expect(
        (
          await main.query(
            "SELECT count(*)::int AS count FROM business.items WHERE id LIKE 'tx-deadlock-%'",
          )
        )[0]?.count,
      ).toBe(2);
      expect(
        (
          await main.query(
            "SELECT last_value::int FROM business.tx_deadlock_sequence",
          )
        )[0]?.last_value,
      ).toBeGreaterThan(2);
    } finally {
      await main.query(
        "DROP TRIGGER tx_deadlock ON business.items; DROP FUNCTION business.tx_deadlock(); DROP SEQUENCE business.tx_deadlock_sequence",
      );
    }
  },
  liveTimeout,
);

live(
  "typed custom participants use the ambient transaction and validate results",
  async () => {
    const plan = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/AtomicQuiet"]!
        .persistence!,
    );
    const child = plan.atomic?.steps[0]?.operation;
    if (!child || !plan.atomic) throw new Error("Missing transaction call");
    child.write = null;
    child.custom = {
      reads: [],
      writes: ["#/stores/main"],
      output_schema: {
        type: "object",
        required: ["id", "value"],
        properties: { id: { type: "string" }, value: { type: "string" } },
        additionalProperties: false,
      },
    };
    let calls = 0;
    const base = new PersistenceRuntime(
      runtime.persistence.connection,
      undefined,
      true,
      undefined,
      new Map([
        [
          child.operation,
          {
            async execute(input, context, connection) {
              calls++;
              expect(context.principal).toBe("actor");
              await connection.query(
                "INSERT INTO business.items(id,value) VALUES($1,$2)",
                [input.id, input.value],
              );
              return { id: input.id!, value: input.value! };
            },
          },
        ],
      ]),
    );
    expect(
      await base.execute(
        plan,
        { id: "tx-custom", value: "custom" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-custom", value: "custom" });
    expect(calls).toBe(1);
    child.custom.output_schema = { not: {} };
    await expect(
      base.execute(
        plan,
        { id: "tx-custom-invalid", value: "invalid" },
        await policies.restore(origin, plan.operation),
      ),
    ).rejects.toThrow("violates");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='tx-custom-invalid'",
        )
      )[0]?.count,
    ).toBe(0);
  },
);

live(
  "query-backed PostgreSQL views preserve native fields and explicit refresh lifecycle",
  async () => {
    const { PostgresDatabaseObjects } =
      await import("#dryv-persistence/objects.runtime");
    const connection = new TypeOrmConnection(main),
      objects = new PostgresDatabaseObjects(connection, "main");
    const read = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/ReadItem"]!
        .persistence!,
    );
    if (!read.read) throw new Error("Missing read");
    read.read.parameters = [];
    read.read.where = [];
    read.read.many = true;
    read.policies = [];
    read.authenticated = false;
    const view = {
      id: "#/schemas/Item/views/current_items",
      namespace: "business",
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
      backend: "postgresql",
      views: [view, materialized],
      routines: [],
    };
    await objects.reconcile(plan);
    await objects.reconcile(plan);
    expect(
      (
        await main.query(
          "SELECT value FROM business.current_items WHERE id='tx-custom'",
        )
      )[0]?.value,
    ).toBe("custom");
    await main.query(
      "INSERT INTO business.items(id,value) VALUES('tx-refresh','later')",
    );
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.item_snapshot WHERE id='tx-refresh'",
        )
      )[0]?.count,
    ).toBe(0);
    await objects.refresh(materialized);
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.item_snapshot WHERE id='tx-refresh'",
        )
      )[0]?.count,
    ).toBe(1);
    await expect(objects.reconcile({ ...plan, views: [view] })).rejects.toThrow(
      "intervention",
    );
    await objects.reconcile({ ...plan, views: [view] }, true);
    await main.query(
      "CREATE OR REPLACE VIEW business.current_items AS SELECT id,value FROM business.items WHERE id='tampered'",
    );
    await expect(objects.reconcile({ ...plan, views: [view] })).rejects.toThrow(
      "drift",
    );
  },
);

live(
  "PostgreSQL functions and procedures reuse the atomic operation body",
  async () => {
    const { compileRoutine, nativeValidationFunction } =
      await import("#dryv-persistence/routines.runtime");
    const plan = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/AtomicQuiet"]!
        .persistence!,
    );
    const routine = {
      id: plan.operation,
      namespace: "business",
      name: "publish_native",
      kind: "function" as const,
      operation: plan,
      dependencies: [],
    };
    await main.query(nativeValidationFunction);
    await main.query(compileRoutine(routine));
    const native = {
      ...plan,
      native: {
        namespace: "business",
        name: "publish_native",
        kind: "function" as const,
      },
    };
    const base = new PersistenceRuntime(runtime.persistence.connection);
    expect(
      await base.execute(
        native,
        { id: "tx-native", value: "function" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-native", value: "function" });
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM _dryv.invalidations",
        )
      )[0]?.count,
    ).toBeGreaterThan(0);
    await main.query(
      compileRoutine({
        ...routine,
        name: "publish_procedure",
        kind: "procedure",
      }),
    );
    expect(
      await base.execute(
        {
          ...native,
          native: {
            namespace: "business",
            name: "publish_procedure",
            kind: "procedure",
          },
        },
        { id: "tx-procedure", value: "procedure" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-procedure", value: "procedure" });
    const invalid = structuredClone(plan);
    if (!invalid.atomic) throw new Error("Missing atomic body");
    invalid.atomic.result = {
      kind: "literal",
      value: null,
      path: [],
      step: null,
      policy: null,
      name: null,
      fields: {},
    };
    await main.query(
      compileRoutine({
        ...routine,
        name: "publish_invalid",
        operation: invalid,
      }),
    );
    await expect(
      base.execute(
        {
          ...native,
          native: {
            namespace: "business",
            name: "publish_invalid",
            kind: "function",
          },
        },
        { id: "tx-native-invalid", value: "rollback" },
        await policies.restore(origin, plan.operation),
      ),
    ).rejects.toThrow("validation_error");
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='tx-native-invalid'",
        )
      )[0]?.count,
    ).toBe(0);
    await expect(
      base.execute(
        native,
        { id: "tx-native-denied", value: "denied" },
        { principal: "actor", policies: new Map() },
      ),
    ).rejects.toThrow();
  },
);

live(
  "managed hooks and native triggers preserve their declared timing and rollback boundary",
  async () => {
    const { reconcileTriggers } =
      await import("#dryv-persistence/hooks.runtime");
    const { nativeValidationFunction } =
      await import("#dryv-persistence/routines.runtime");
    await main.query(nativeValidationFunction);
    await main.query(
      `CREATE TABLE IF NOT EXISTS _dryv.hook_jobs(id text PRIMARY KEY,plan jsonb NOT NULL,input jsonb NOT NULL,principal text,origin jsonb NOT NULL,status text NOT NULL DEFAULT 'pending')`,
    );
    const plan = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/AtomicQuiet"]!
        .persistence!,
    );
    const child = plan.atomic?.steps[0]?.operation;
    if (!child) throw new Error("Missing write plan");
    const read = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/ReadItem"]!
        .persistence!,
    );
    read.policies = [];
    const schema = child.schemas.find((item) => item.id === "#/schemas/Item");
    if (!schema) throw new Error("Missing table plan");
    const definition = {
      name: "ReadAfterInsert",
      event: "insert" as const,
      timing: "after" as const,
      coverage: "managed-writes" as const,
      operation: { $ref: read.operation },
      inputs: { id: { source: "current" as const, path: ["id"] } },
    };
    child.hooks = [{ definition, operation: read }];
    const base = new PersistenceRuntime(runtime.persistence.connection);
    expect(
      await base.execute(
        plan,
        { id: "tx-managed-hook", value: "after" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-managed-hook", value: "after" });
    child.hooks[0]!.definition = { ...definition, timing: "before" };
    await expect(
      base.execute(
        plan,
        { id: "tx-hook-veto", value: "before" },
        await policies.restore(origin, plan.operation),
      ),
    ).rejects.toThrow();
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='tx-hook-veto'",
        )
      )[0]?.count,
    ).toBe(0);
    const hook = {
      id: "#/schemas/Item/hooks/ReadAfterInsert",
      schema,
      hook: {
        definition: { ...definition, coverage: "all-writes" as const },
        operation: read,
      },
    };
    await new TypeOrmConnection(main).transaction((unit) =>
      reconcileTriggers(unit, "main", [hook]),
    );
    await main.query(
      "INSERT INTO business.items(id,value) VALUES('tx-direct-hook','direct')",
    );
    await new TypeOrmConnection(main).transaction((unit) =>
      reconcileTriggers(
        unit,
        "main",
        [
          {
            ...hook,
            hook: {
              ...hook.hook,
              definition: { ...hook.hook.definition, timing: "before" },
            },
          },
        ],
        true,
      ),
    );
    await expect(
      main.query(
        "INSERT INTO business.items(id,value) VALUES('tx-native-veto','bad')",
      ),
    ).rejects.toThrow();
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.items WHERE id='tx-native-veto'",
        )
      )[0]?.count,
    ).toBe(0);
    await new TypeOrmConnection(main).transaction((unit) =>
      reconcileTriggers(unit, "main", [], true),
    );
  },
);

(url && redisUrl && process.env.DRYV_MONGODB_TEST_URL ? test : test.skip)(
  "MongoDB durable participants recover receipts and compensate through the PostgreSQL coordinator",
  async () => {
    const { MongoClient } = await import("mongodb");
    const { MongoExecutionParticipant } =
      await import("#mongo-execution/execution.mongodb");
    const client = new MongoClient(process.env.DRYV_MONGODB_TEST_URL!);
    await client.connect();
    const database = client.db(
      "dryv_participant_" + randomUUID().replaceAll("-", ""),
    );
    try {
      await database.createCollection("items");
      await database
        .collection("items")
        .createIndex({ id: 1 }, { unique: true });
      const participant = new MongoExecutionParticipant(
        client,
        database,
        "main",
        new Map([["#/schemas/Item", "items"]]),
      );
      const connections = new Map([
        ["control", new TypeOrmConnection(control)],
      ]);
      const execution = new DurableExecution(
        codec,
        mongoDigest,
        mongoDocument,
        connections,
        policies,
        handlers,
        new PersistenceRuntime(new StoreConnections(connections)),
        new Map([["main", participant]]),
      );
      await execution.register();
      const agent = new ExecutionWorker(
        execution,
        {
          async command(args) {
            return redis.send(args[0]!, args.slice(1));
          },
        },
        { ...options, consumer: "mongo-participant" },
      );
      await agent.setup();
      const job = await execution.submit(
        "#/operations/Atomic",
        { id: "mongo-durable", value: "committed" },
        origin,
      );
      await agent.executeJob(job);
      expect((await execution.coordinator.get("jobs", job))?.status).toBe(
        "completed",
      );
      expect((await participant.receipt(job))?.result).toEqual({
        id: "mongo-durable",
        value: "committed",
      });
      await execution.coordinator.transaction(async (unit) => {
        const entry = await execution.coordinator.get("jobs", job, unit, true);
        if (entry?.payload.kind !== "job") throw new Error("Missing job");
        entry.status = "pending";
        entry.payload = { ...entry.payload, result: null };
        await execution.coordinator.save("jobs", entry, unit);
      });
      await agent.executeJob(job);
      expect(
        await database
          .collection("items")
          .countDocuments({ id: "mongo-durable" }),
      ).toBe(1);
      const run = await execution.scheduler.start(
        "#/workflows/Compensate",
        [
          { id: "mongo-compensated", value: "undo" },
          { id: "mongo-compensated" },
        ],
        origin,
      );
      for (let index = 0; index < 14; index++) await agent.tick();
      expect((await execution.coordinator.get("runs", run))?.status).toBe(
        "compensated",
      );
      expect(
        await database
          .collection("items")
          .countDocuments({ id: "mongo-compensated" }),
      ).toBe(0);
    } finally {
      await database.dropDatabase();
      await client.close();
    }
  },
  liveTimeout,
);

live(
  "PostgreSQL query expressions and boolean filters reuse canonical rule plans",
  async () => {
    const plan = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/ReadItem"]!
        .persistence!,
    );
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
      value: "tx-native",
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
    const base = new PersistenceRuntime(runtime.persistence.connection);
    expect(
      await base.execute(
        plan,
        {},
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-native", value: "function", matches: true });
    const { viewQuery } = await import("#dryv-persistence/objects.runtime");
    const view = {
      id: "computed",
      namespace: "business",
      name: "computed_items",
      materialized: false,
      read: plan,
      dependencies: ["#/schemas/Item"],
    };
    await main.query(
      `CREATE VIEW business.computed_items AS ${viewQuery(view)}`,
    );
    expect(
      (
        await main.query(
          "SELECT matches FROM business.computed_items WHERE id='tx-native'",
        )
      )[0]?.matches,
    ).toBe(true);
  },
);

live(
  "the shared relationship/count query lowers to SQL joins and nested selections",
  async () => {
    const plan = (await runtime.plan(digest)).operations[
      "#/operations/ItemTree"
    ]!.persistence!;
    await main.query(
      "INSERT INTO business.children(id,\"parentId\",value) VALUES('a','tx-native','one'),('b','tx-native','two')",
    );
    const base = new PersistenceRuntime(
      runtime.persistence.connection,
      undefined,
      false,
    );
    const output = await base.execute(
      plan,
      {},
      await policies.restore(origin, plan.operation),
    );
    if (!Array.isArray(output)) throw new Error("Expected rows");
    const selected = output.find(
      (item) =>
        item !== null &&
        typeof item === "object" &&
        !Array.isArray(item) &&
        item.id === "tx-native",
    );
    expect(selected).toEqual({
      id: "tx-native",
      children: [
        { id: "a", value: "one" },
        { id: "b", value: "two" },
      ],
      count: 2,
    });
  },
);

live(
  "native custom functions participate through explicit bindings and observed contracts",
  async () => {
    const { compileRoutine, reconcileRoutines, nativeValidationFunction } =
      await import("#dryv-persistence/routines.runtime");
    const plan = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/AtomicQuiet"]!
        .persistence!,
    );
    const call = plan.atomic?.steps[0]?.operation;
    if (!call || !plan.atomic) throw new Error("Missing body");
    const original = structuredClone(call);
    await main.query(nativeValidationFunction);
    await main.query(
      compileRoutine({
        id: "custom",
        namespace: "business",
        name: "custom_native_create",
        kind: "function",
        operation: original,
        dependencies: [],
      }),
    );
    call.write = null;
    call.custom = {
      reads: [],
      writes: ["#/stores/main"],
      output_schema: plan.atomic.steps[0]!.output_schema,
    };
    call.native = {
      namespace: "business",
      name: "custom_native_create",
      kind: "function",
    };
    const provided = {
      id: call.operation,
      namespace: "business",
      name: "custom_native_create",
      kind: "function" as const,
      provided: true,
      operation: call,
      dependencies: [],
    };
    await new TypeOrmConnection(main).transaction((unit) =>
      reconcileRoutines(unit, "custom-proof", [provided]),
    );
    await new TypeOrmConnection(main).transaction((unit) =>
      reconcileRoutines(unit, "custom-proof", [provided]),
    );
    await main.query(
      compileRoutine({
        id: plan.operation,
        namespace: "business",
        name: "custom_composition",
        kind: "function",
        operation: plan,
        dependencies: [],
      }),
    );
    const base = new PersistenceRuntime(runtime.persistence.connection);
    expect(
      await base.execute(
        {
          ...plan,
          native: {
            namespace: "business",
            name: "custom_composition",
            kind: "function",
          },
        },
        { id: "tx-native-custom", value: "composed" },
        await policies.restore(origin, plan.operation),
      ),
    ).toEqual({ id: "tx-native-custom", value: "composed" });
  },
);

live(
  "after-commit SQL hooks park on revoked authorization and resume without replay",
  async () => {
    const { PostgresHookJobs } =
      await import("#dryv-persistence/hooks.runtime");
    const { createHash } = await import("node:crypto");
    const { stable, json } = await import("#dryv-persistence/values.runtime");
    const plan = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/AtomicQuiet"]!
        .persistence!,
    );
    const write = plan.atomic?.steps[0]?.operation;
    if (!write) throw new Error("Missing write");
    const read = structuredClone(
      (await runtime.plan(digest)).operations["#/operations/ReadItem"]!
        .persistence!,
    );
    write.hooks = [
      {
        definition: {
          name: "AfterCommit",
          event: "insert",
          timing: "after-commit",
          coverage: "managed-writes",
          operation: { $ref: read.operation },
          inputs: { id: { source: "current", path: ["id"] } },
        },
        operation: read,
      },
    ];
    const base = new PersistenceRuntime(runtime.persistence.connection);
    await base.execute(
      plan,
      { id: "tx-after-commit", value: "queued" },
      await policies.restore(origin, plan.operation),
    );
    let allowed = false;
    const key = createHash("sha256")
      .update(stable(json(read)))
      .digest("hex");
    const jobs = new PostgresHookJobs(
      base,
      new TypeOrmConnection(main),
      new Map([[key, read]]),
      {
        async resolve() {
          if (!allowed) throw new Error("permission revoked");
          return policies.restore(origin, read.operation);
        },
      },
    );
    expect(await jobs.drain()).toBe(0);
    const parked = await main.query(
      "SELECT id,status FROM _dryv.hook_jobs WHERE input->>'id'='tx-after-commit'",
    );
    expect(parked[0]?.status).toBe("parked");
    await expect(jobs.retry(parked[0]!.id, async () => false)).rejects.toThrow(
      "authorization",
    );
    allowed = true;
    await jobs.retry(parked[0]!.id, async () => true);
    expect(await jobs.drain()).toBe(1);
    expect(await jobs.drain()).toBe(0);
  },
);

live(
  "a delayed relay publishes each outbox record once per batch and retries next tick",
  async () => {
    const job = await runtime.submit(
      "#/operations/Echo",
      { value: "slow-relay" },
      origin,
    );
    const copies: string[] = [];
    const delayed = new ExecutionWorker(
      runtime,
      {
        async command(args) {
          if (args[0] === "XADD") {
            const body = JSON.parse(args[args.length - 1]!) as {
              record: { message: string };
            };
            if (body.record.message === job) copies.push(job);
          }
          return redis.send(args[0]!, args.slice(1));
        },
      },
      { ...options, receiptSeconds: 0.000001 },
    );
    await delayed.relayOnce(4);
    expect(copies).toHaveLength(1);
    await delayed.relayOnce(4);
    expect(copies).toHaveLength(2);
    await worker.executeJob(job);
    await delayed.relayOnce(4);
    expect(copies).toHaveLength(2);
  },
  liveTimeout,
);

live(
  "pure PostgreSQL snapshots deploy cross-table guards without a lifecycle adapter",
  async () => {
    const { compilePostgresObjects } =
      await import("#dryv-persistence/snapshot.runtime");
    const document = await runtime.plan(digest);
    const read = structuredClone(
      document.operations["#/operations/ReadItem"]!.persistence!,
    );
    read.policies = [];
    read.authenticated = false;
    read.scope = [];
    read.cache_seconds = null;
    const tree = document.operations["#/operations/ItemTree"]!.persistence!;
    const child = tree.schemas.find(
      (schema) => schema.id === "#/schemas/Child",
    );
    if (!child) throw new Error("Child schema required");
    const hook = {
      id: "#/schemas/Child/hooks/RequireParent",
      schema: child,
      hook: {
        definition: {
          name: "RequireParent",
          event: "insert" as const,
          timing: "before" as const,
          coverage: "all-writes" as const,
          operation: { $ref: read.operation },
          inputs: { id: { source: "current" as const, path: ["parentId"] } },
        },
        operation: read,
      },
    };
    const objects = {
      store: "main",
      backend: "postgresql",
      views: [],
      routines: [],
      hooks: [hook],
    };
    const sql = compilePostgresObjects(objects);
    expect(sql).toBe(compilePostgresObjects(objects));
    expect(sql).not.toContain("execution_control");
    await main.query(sql);
    await main.query(
      "INSERT INTO business.children(id,\"parentId\",value) VALUES('snapshot-good','tx-native','guard')",
    );
    await expect(
      main.query(
        "INSERT INTO business.children(id,\"parentId\",value) VALUES('snapshot-bad','missing-parent','guard')",
      ),
    ).rejects.toThrow();
    expect(
      (
        await main.query(
          "SELECT count(*)::int AS count FROM business.children WHERE id='snapshot-bad'",
        )
      )[0]?.count,
    ).toBe(0);
    const managed = structuredClone(objects);
    managed.hooks[0]!.hook.definition.coverage =
      "managed-writes" as typeof hook.hook.definition.coverage;
    expect(() => compilePostgresObjects(managed)).toThrow("Managed-write");
    expect(
      compilePostgresObjects({
        ...objects,
        hooks: [],
        routines: [
          {
            id: "custom",
            namespace: "business",
            name: "project_supplied",
            kind: "function",
            provided: true,
            operation: read,
            dependencies: [],
          },
        ],
      }),
    ).not.toContain('CREATE OR REPLACE FUNCTION "business"."project_supplied"');
  },
  liveTimeout,
);

live("generated foundation SQL enforces null-equal unique keys", async () => {
  expect(sql.main).toContain("NULLS NOT DISTINCT");
  await main.query(
    "INSERT INTO business.null_keys(id,value) VALUES('first-null',NULL)",
  );
  await expect(
    main.query(
      "INSERT INTO business.null_keys(id,value) VALUES('second-null',NULL)",
    ),
  ).rejects.toThrow();
  expect(
    (
      await main.query("SELECT count(*)::int AS count FROM business.null_keys")
    )[0]?.count,
  ).toBe(1);
});

live(
  "the authored UUID guard compiles through the built provider and enforces its typed rule",
  async () => {
    const { compilePostgresObjects } =
      await import("#dryv-persistence/snapshot.runtime");
    await main.query(sql.guard);
    await main.query(
      'CREATE TABLE geo.areas(id uuid PRIMARY KEY,"levelId" uuid NOT NULL)',
    );
    const positive = "11111111-1111-4111-8111-111111111111",
      negative = "22222222-2222-4222-8222-222222222222";
    await main.query("INSERT INTO geo.levels(id,depth) VALUES($1,1),($2,0)", [
      positive,
      negative,
    ]);
    const area = {
      id: "#/schemas/Area",
      store: "main",
      namespace: "geo",
      table: "areas",
      fields: [
        {
          ...guardPlan.input_fields[0]!,
          name: "levelId",
          column: "levelId",
          column_snake: "level_id",
        },
      ],
      checks: [],
    };
    const hook = {
      id: "area-positive-level",
      schema: area,
      hook: {
        definition: {
          name: "PositiveLevel",
          event: "insert" as const,
          timing: "before" as const,
          coverage: "all-writes" as const,
          operation: { $ref: guardPlan.operation },
          inputs: {
            levelId: { source: "current" as const, path: ["levelId"] },
          },
        },
        operation: guardPlan,
      },
    };
    const ddl = compilePostgresObjects({
      store: "main",
      backend: "postgresql",
      views: [],
      routines: [],
      hooks: [hook],
    });
    await main.query(ddl);
    await main.query('INSERT INTO geo.areas(id,"levelId") VALUES($1,$2)', [
      randomUUID(),
      positive,
    ]);
    await expect(
      main.query('INSERT INTO geo.areas(id,"levelId") VALUES($1,$2)', [
        randomUUID(),
        negative,
      ]),
    ).rejects.toThrow("shallow_level");
    expect(
      (await main.query("SELECT count(*)::int AS count FROM geo.areas"))[0]
        ?.count,
    ).toBe(1);
  },
  liveTimeout,
);
