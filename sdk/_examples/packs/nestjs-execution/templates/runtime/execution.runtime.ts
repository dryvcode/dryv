import type { OperationEffect } from "#dryv-persistence/persistence.types";
import { transactionConflict } from "#dryv-persistence/persistence.runtime";
import { randomUUID } from "node:crypto";
import {
  PersistenceRuntime,
  json,
} from "#dryv-persistence/persistence.runtime";
import type { PersistenceDurability } from "#dryv-persistence/persistence.types";
import { ExecutionCodec, canonical, identity } from "./execution.codec";
import { Ledger } from "./execution.ledger";
import { WorkflowScheduler } from "./execution.workflow";
import type {
  Entry,
  Receipt,
  DurableParticipant,
  EventEnvelope,
  ExecutionPlan,
  ExternalHandler,
  Job,
  Json,
  OperationPlan,
  Origin,
  Plan,
  PolicyAdapter,
  QueryConnection,
  Row,
  TransactionConnection,
  TrustedContext,
  ValueSource,
} from "./execution.types";

export function object(value: Json): Row {
  if (value === null || typeof value !== "object" || Array.isArray(value))
    throw new Error("Expected a named input object");
  return value;
}
export function path(value: Json, segments: string[]): Json {
  let current = value;
  for (const part of segments) {
    if (Array.isArray(current)) {
      const index = Number(part);
      if (
        !Number.isSafeInteger(index) ||
        index < 0 ||
        current[index] === undefined
      )
        throw new Error("Missing indexed execution value");
      current = current[index]!;
    } else {
      const fields = object(current);
      if (!Object.hasOwn(fields, part))
        throw new Error(`Missing execution value ${part}`);
      current = fields[part]!;
    }
  }
  return current;
}
function payload(
  source: ValueSource,
  input: Json,
  output: Json,
  context: TrustedContext,
): Json {
  switch (source.kind) {
    case "input":
      return path(input, source.path);
    case "output":
      return path(output, source.path);
    case "literal":
      return source.value;
    case "policy": {
      const provided =
        source.policy === null
          ? undefined
          : context.policies.get(source.policy.$ref);
      if (
        !provided ||
        source.name === null ||
        provided[source.name] === undefined
      )
        throw new Error("Missing trusted event payload binding");
      return path(provided[source.name]!, source.path);
    }
    case "object": {
      const result: Row = Object.create(null);
      for (const [name, value] of Object.entries(source.fields))
        result[name] = payload(value, input, output, context);
      return result;
    }
  }
}
export class DurableExecution implements PersistenceDurability {
  readonly ledgers = new Map<string, Ledger>();
  readonly coordinator: Ledger;
  readonly plans = new Map<string, ExecutionPlan>();
  readonly persistence: PersistenceRuntime;
  readonly scheduler: WorkflowScheduler;
  constructor(
    readonly codec: ExecutionCodec,
    readonly digest: string,
    readonly document: string,
    connections: ReadonlyMap<string, TransactionConnection>,
    readonly policies: PolicyAdapter,
    readonly external: ReadonlyMap<string, ExternalHandler>,
    persistence: PersistenceRuntime,
    readonly participants: ReadonlyMap<string, DurableParticipant> = new Map(),
  ) {
    const plan = codec.plan(digest, document);
    this.plans.set(digest, plan);
    for (const store of plan.stores) {
      const connection = connections.get(store.name);
      if (!connection) {
        if (
          store.name !== plan.coordinator &&
          this.participants.has(store.name)
        )
          continue;
        throw new Error(`Missing execution connection ${store.name}`);
      }
      this.ledgers.set(
        store.name,
        new Ledger(connection, store.namespace, codec, plan.application),
      );
    }
    const coordinator = this.ledgers.get(plan.coordinator);
    if (!coordinator) throw new Error("Missing coordinator");
    this.coordinator = coordinator;
    this.persistence = persistence;
    this.scheduler = new WorkflowScheduler(this);
    for (const operation of Object.values(plan.operations))
      if (operation.external) {
        const handler = external.get(operation.id);
        if (!handler?.idempotent)
          throw new Error(
            `External handler ${operation.id} must explicitly implement idempotency`,
          );
      }
  }
  async register(): Promise<void> {
    const plan = this.plans.get(this.digest)!;
    await this.coordinator.put(
      "plans",
      this.digest,
      { kind: "plan", digest: this.digest, document: this.document },
      "completed",
    );
    const stored = await this.coordinator.get("plans", this.digest);
    if (
      stored?.payload.kind !== "plan" ||
      stored.payload.document !== this.document
    )
      throw new Error("Immutable execution plan collision");
    for (const name of plan.workflows ? Object.keys(plan.workflows) : [])
      if (!name.startsWith("#/workflows/"))
        throw new Error("Invalid workflow identity");
  }
  async plan(digest: string): Promise<ExecutionPlan> {
    const cached = this.plans.get(digest);
    if (cached) return cached;
    const stored = await this.coordinator.get("plans", digest);
    if (stored?.payload.kind !== "plan")
      throw new Error(`Pinned execution plan ${digest} unavailable`);
    const plan = this.codec.plan(digest, stored.payload.document);
    this.plans.set(digest, plan);
    return plan;
  }
  async operation(digest: string, target: string): Promise<OperationPlan> {
    const op = (await this.plan(digest)).operations[target];
    if (!op)
      throw new Error("Operation is not registered by this execution plan");
    return op;
  }
  async trusted(op: OperationPlan, origin: Origin): Promise<TrustedContext> {
    const context = await this.policies.restore(origin, op.id);
    if (op.authenticated && !context.principal)
      throw new Error("Missing authenticated execution principal");
    for (const policy of op.policies)
      if (!context.policies.has(policy))
        throw new Error(`Execution policy ${policy} not satisfied`);
    return context;
  }
  async eventEnvelopes(
    digest: string,
    op: OperationPlan,
    key: string,
    input: Json,
    result: Json,
    origin: Origin,
    context: TrustedContext,
  ): Promise<EventEnvelope[]> {
    const resultEvents: EventEnvelope[] = [];
    const plan = await this.plan(digest);
    for (const event of op.emitted_events) {
      const definition = plan.events[event];
      if (!definition) throw new Error(`Unregistered emitted event ${event}`);
      const binding = op.emissions.find((item) => item.event.$ref === event);
      const value = this.codec.value(
        definition.payload,
        binding ? payload(binding.payload, input, result, context) : null,
      );
      const envelope: EventEnvelope = {
        kind: "event",
        id: identity(key, event),
        event,
        payload: value,
        origin,
        plan_digest: digest,
        causation: key,
      };
      resultEvents.push(envelope);
    }
    return resultEvents;
  }
  async emit(
    ledger: Ledger,
    connection: QueryConnection,
    digest: string,
    op: OperationPlan,
    key: string,
    input: Json,
    result: Json,
    origin: Origin,
    context: TrustedContext,
  ): Promise<void> {
    for (const envelope of await this.eventEnvelopes(
      digest,
      op,
      key,
      input,
      result,
      origin,
      context,
    ))
      await ledger.put(
        "outbox",
        envelope.id,
        { kind: "outbox", topic: "events", message: envelope },
        "pending",
        connection,
      );
  }
  async participantReceipt(
    op: OperationPlan,
    key: string,
  ): Promise<{ status: "completed"; payload: Receipt } | null> {
    const participant = op.persistence?.store
      ? this.participants.get(op.persistence.store)
      : undefined;
    if (participant) {
      const receipt = await participant.receipt(key);
      return receipt
        ? { status: "completed", payload: { kind: "receipt", ...receipt } }
        : null;
    }
    const ledger = op.persistence?.store
      ? this.ledgers.get(op.persistence.store)
      : this.coordinator;
    if (!ledger) throw new Error("Missing participant");
    const receipt = await ledger.get("receipts", key);
    return receipt?.payload.kind === "receipt" && receipt.status === "completed"
      ? { status: "completed", payload: receipt.payload }
      : null;
  }
  async executeParticipant(
    digest: string,
    op: OperationPlan,
    key: string,
    input: Json,
    origin: Origin,
    context: TrustedContext,
  ): Promise<Json> {
    const participant = op.persistence?.store
      ? this.participants.get(op.persistence.store)
      : undefined;
    if (!participant) throw new Error("Missing native participant");
    return this.codec.value(
      op.output_schema,
      await participant.execute(
        op,
        key,
        input,
        origin,
        context,
        async (effects) => {
          const events: EventEnvelope[] = [];
          for (const [index, effect] of effects.entries())
            events.push(
              ...(await this.eventEnvelopes(
                digest,
                await this.operation(digest, effect.operation),
                index === effects.length - 1 && effect.operation === op.id
                  ? key
                  : identity(key, "child", String(index), effect.operation),
                effect.input,
                effect.result,
                origin,
                context,
              )),
            );
          return events;
        },
      ),
    );
  }
  async local(
    digest: string,
    op: OperationPlan,
    key: string,
    input: Json,
    origin: Origin,
    context: TrustedContext,
    work: (connection: QueryConnection) => Promise<Json>,
    effects: OperationEffect[] = [],
    infrastructureOnly = false,
  ): Promise<Json> {
    await this.plan(digest);
    const ledger = op.persistence?.store
      ? this.ledgers.get(op.persistence.store)
      : this.coordinator;
    if (!ledger) throw new Error("Unknown operation execution store");
    const inputHash = identity(
      op.id,
      canonical(input),
      canonical({ principal: origin.principal, attributes: origin.attributes }),
    );
    return ledger.transaction(
      async (connection) => {
        await ledger.put(
          "receipts",
          key,
          {
            kind: "receipt",
            input_hash: inputHash,
            result: null,
            invalidates: op.persistence?.invalidates ?? [],
          },
          "running",
          connection,
        );
        const receipt = await ledger.get("receipts", key, connection, true);
        if (receipt?.payload.kind !== "receipt")
          throw new Error("Missing operation receipt");
        if (receipt.payload.input_hash !== inputHash)
          throw new Error(
            "Idempotency key reused with different input or scope",
          );
        if (receipt.status === "completed")
          return this.codec.value(op.output_schema, receipt.payload.result);
        if (op.timeout !== null)
          await connection.query(
            "SELECT set_config('statement_timeout',$1,true)",
            [String(op.timeout * 1000)],
          );
        const result = this.codec.value(
          op.output_schema,
          await work(connection),
        );
        for (const [index, effect] of effects.entries())
          await this.emit(
            ledger,
            connection,
            digest,
            await this.operation(digest, effect.operation),
            identity(key, "child", String(index), effect.operation),
            effect.input,
            effect.result,
            origin,
            context,
          );
        await this.emit(
          ledger,
          connection,
          digest,
          op,
          key,
          input,
          result,
          origin,
          context,
        );
        receipt.payload = {
          ...receipt.payload,
          result,
          invalidates: [
            ...new Set([
              ...receipt.payload.invalidates,
              ...effects.flatMap((item) => item.invalidates),
            ]),
          ],
        };
        receipt.status = "completed";
        if (!(await ledger.save("receipts", receipt, connection)))
          throw new Error("Receipt fence lost");
        return result;
      },
      {
        isolation: op.persistence?.atomic?.isolation,
        readOnly: !infrastructureOnly && op.persistence?.atomic?.read_only,
        timeoutSeconds: op.timeout,
      },
    );
  }
  key(
    plan: ExecutionPlan,
    op: OperationPlan,
    input: Json,
    origin: Origin,
  ): string {
    if (op.idempotency === null) return randomUUID();
    const value = object(input)[op.idempotency];
    if (value === undefined || value === null)
      throw new Error("Missing explicit idempotency key");
    return identity(
      plan.application,
      op.id,
      origin.principal ?? "",
      canonical(origin.attributes),
      canonical(value),
    );
  }
  async execute(
    plan: Plan,
    input: Row,
    context: TrustedContext,
    work: (connection: QueryConnection) => Promise<Json>,
    effects: OperationEffect[] = [],
  ): Promise<Json> {
    const definition = await this.operation(this.digest, plan.operation);
    const canonicalPlan = await this.plan(this.digest);
    if (
      definition.persistence === null ||
      canonical(json(plan)) !== canonical(json(definition.persistence))
    )
      throw new Error(
        "Persistence plan does not match the pinned durable execution plan",
      );
    const value = this.codec.value(definition.input_schema, input);
    const origin = await this.policies.capture(context);
    const key = this.key(canonicalPlan, definition, value, origin);
    if (plan.store && this.participants.has(plan.store))
      return this.executeParticipant(
        this.digest,
        definition,
        key,
        value,
        origin,
        context,
      );
    for (let attempt = 0; ; attempt++) {
      effects.length = 0;
      try {
        const result = definition.persistence?.atomic?.read_only
          ? await this.readOnly(
              this.digest,
              definition,
              key,
              value,
              origin,
              context,
            )
          : await this.local(
              this.digest,
              definition,
              key,
              value,
              origin,
              context,
              work,
              effects,
            );
        await this.invalidate(definition, key);
        return result;
      } catch (error) {
        if (
          !definition.persistence?.atomic ||
          !transactionConflict(error) ||
          attempt + 1 >= definition.max_attempts
        )
          throw error;
        await new Promise((resolve) =>
          setTimeout(resolve, definition.backoff * 1000),
        );
      }
    }
  }
  private async readOnly(
    digest: string,
    op: OperationPlan,
    key: string,
    input: Json,
    origin: Origin,
    context: TrustedContext,
  ): Promise<Json> {
    const plan = op.persistence;
    if (!plan?.atomic?.read_only || !plan.store)
      throw new Error("Expected a read-only transaction");
    const ledger = this.ledgers.get(plan.store);
    if (!ledger) throw new Error("Missing read-only participant");
    const prior = await ledger.get("receipts", key);
    if (prior?.payload.kind === "receipt" && prior.status === "completed")
      return this.local(
        digest,
        op,
        key,
        input,
        origin,
        context,
        async () =>
          prior.payload.kind === "receipt" ? prior.payload.result : null,
        [],
        true,
      );
    const result = await ledger.connection.transaction(
      (connection) =>
        this.persistence.executeInUnitOfWork(plan, input, context, connection),
      {
        isolation: plan.atomic.isolation,
        readOnly: true,
        timeoutSeconds: op.timeout,
      },
    );
    return this.local(
      digest,
      op,
      key,
      input,
      origin,
      context,
      async () => result,
      [],
      true,
    );
  }
  private async invalidate(op: OperationPlan, key: string): Promise<void> {
    const ledger = op.persistence?.store
      ? this.ledgers.get(op.persistence.store)
      : this.coordinator;
    if (!ledger) throw new Error("Missing participant");
    const receipt = await ledger.get("receipts", key);
    if (receipt?.payload.kind === "receipt" && this.persistence.cache)
      for (const target of receipt.payload.invalidates)
        await this.persistence.cache.invalidate(target);
  }

  async submit(
    target: string,
    input: Json,
    origin: Origin,
    digest = this.digest,
    token: string | null = null,
    key?: string,
  ): Promise<string> {
    const plan = await this.plan(digest);
    const op = await this.operation(digest, target);
    const value = this.codec.value(op.input_schema, input);
    await this.trusted(op, origin);
    const id = key ?? this.key(plan, op, value, origin);
    const inputHash = identity(
      target,
      canonical(value),
      canonical({ principal: origin.principal, attributes: origin.attributes }),
    );
    await this.coordinator.transaction(async (connection) => {
      const job: Job = {
        kind: "job",
        target,
        input: value,
        input_hash: inputHash,
        plan_digest: digest,
        origin,
        token,
        attempts: 0,
        result: null,
        error: null,
      };
      await this.coordinator.put("jobs", id, job, "pending", connection);
      const prior = await this.coordinator.get("jobs", id, connection, true);
      if (
        prior?.payload.kind !== "job" ||
        prior.payload.input_hash !== inputHash
      )
        throw new Error("Idempotent submission conflicts with prior request");
      await this.coordinator.put(
        "outbox",
        identity("command", id),
        { kind: "outbox", topic: "commands", message: id },
        "pending",
        connection,
      );
    });
    return id;
  }
  async perform(entry: Entry<Job>, signal: AbortSignal): Promise<Json> {
    const job = entry.payload;
    const op = await this.operation(job.plan_digest, job.target);
    this.codec.value(op.input_schema, job.input);
    const context = await this.trusted(op, job.origin);
    if (op.persistence?.store && this.participants.has(op.persistence.store))
      return this.executeParticipant(
        job.plan_digest,
        op,
        entry.id,
        job.input,
        job.origin,
        context,
      );
    if (op.persistence?.atomic?.read_only)
      return this.readOnly(
        job.plan_digest,
        op,
        entry.id,
        job.input,
        job.origin,
        context,
      );
    if (op.persistence) {
      const effects: OperationEffect[] = [];
      const result = await this.local(
        job.plan_digest,
        op,
        entry.id,
        job.input,
        job.origin,
        context,
        (connection) =>
          this.persistence.executeInUnitOfWork(
            op.persistence!,
            job.input,
            context,
            connection,
            effects,
          ),
        effects,
      );
      await this.invalidate(op, entry.id);
      return result;
    }
    const receipt = await this.coordinator.get("receipts", entry.id);
    if (receipt?.payload.kind === "receipt" && receipt.status === "completed") {
      if (receipt.payload.input_hash !== job.input_hash)
        throw new Error("External receipt input mismatch");
      return this.codec.value(op.output_schema, receipt.payload.result);
    }
    const handler = this.external.get(job.target);
    if (!handler?.idempotent)
      throw new Error("Missing idempotent external handler");
    const result = this.codec.value(
      op.output_schema,
      await handler.execute(job.input, context, entry.id, signal),
    );
    return this.local(
      job.plan_digest,
      op,
      entry.id,
      job.input,
      job.origin,
      context,
      async () => result,
    );
  }
  async action(
    action: "retry" | "cancel",
    target: string,
    reason: string,
  ): Promise<void> {
    if (!reason.trim()) throw new Error("An operator reason is required");
    const actor = await this.policies.authorizeAction(action, target);
    if (!actor) throw new Error("Operator authorization required");
    await this.coordinator.transaction(async (connection) => {
      const peek = await this.coordinator.get("jobs", target, connection);
      if (peek?.payload.kind === "job" && peek.payload.token) {
        const token = await this.coordinator.get(
          "tokens",
          peek.payload.token,
          connection,
        );
        if (token?.payload.kind === "token")
          await this.scheduler.lock(token.payload.run, connection);
      } else if (peek?.payload.kind === "job" && peek.payload.recovery) {
        const recovery = await this.coordinator.get(
          "recoveries",
          peek.payload.recovery,
          connection,
        );
        if (recovery?.payload.kind === "recovery")
          await this.scheduler.lock(recovery.payload.run, connection);
      } else if (!peek) {
        const recovery = await this.coordinator.get(
          "recoveries",
          target,
          connection,
        );
        await this.scheduler.lock(
          recovery?.payload.kind === "recovery" ? recovery.payload.run : target,
          connection,
        );
      }
      const job = await this.coordinator.get("jobs", target, connection, true);
      const run = job
        ? undefined
        : await this.coordinator.get("runs", target, connection, true);
      const inbox =
        job || run
          ? undefined
          : await this.coordinator.get("inbox", target, connection, true);
      const recovery =
        job || run || inbox
          ? undefined
          : await this.coordinator.get("recoveries", target, connection, true);
      const entry = job ?? run ?? inbox ?? recovery;
      if (!entry) throw new Error("Execution target not found");
      if (action === "retry" && entry.status !== "parked")
        throw new Error("Only parked executions can be retried");
      if (action === "cancel" && entry.status === "completed")
        throw new Error("Completed effects cannot be cancelled");
      if (
        entry.payload.kind === "run" &&
        action === "cancel" &&
        (await this.scheduler.definition(entry.payload)).on_cancel ===
          "compensate"
      ) {
        await this.scheduler.recovery.begin(entry.id, "cancel", connection);
        await this.coordinator.put(
          "actions",
          randomUUID(),
          { kind: "action", actor, reason, action, target },
          "completed",
          connection,
        );
        return;
      }
      entry.status = action === "retry" ? "pending" : "cancelled";
      if (entry.payload.kind === "recovery" && action === "retry")
        entry.status = "running";
      entry.lease = null;
      entry.lease_until = null;
      entry.due = await this.coordinator.after(0, connection);
      if (entry.payload.kind === "run" && action === "retry") {
        const restored = { ...entry, payload: entry.payload };
        await this.scheduler.retryRun(restored, connection);
        entry.payload = restored.payload;
        entry.status = restored.status;
      }
      if (entry.payload.kind === "job") {
        entry.payload = {
          ...entry.payload,
          attempts: 0,
          error: null,
          reconciling:
            entry.payload.error === "unknown_effect_outcome" ||
            entry.payload.reconciling === true,
        };
        if (entry.payload.recovery && action === "retry") {
          const recovery = await this.coordinator.get(
            "recoveries",
            entry.payload.recovery,
            connection,
            true,
          );
          if (recovery?.payload.kind === "recovery") {
            recovery.status = "running";
            await this.coordinator.save("recoveries", recovery, connection);
          }
        }
        if (action === "retry") {
          await this.coordinator.put(
            "outbox",
            identity("retry", target, randomUUID()),
            { kind: "outbox", topic: "commands", message: target },
            "pending",
            connection,
          );
          if (entry.payload.token && !entry.payload.reconciling) {
            const token = await this.coordinator.get(
              "tokens",
              entry.payload.token,
              connection,
              true,
            );
            if (token?.payload.kind === "token") {
              token.status = "waiting";
              await this.coordinator.save("tokens", token, connection);
              const run = await this.coordinator.get(
                "runs",
                token.payload.run,
                connection,
                true,
              );
              if (run?.payload.kind === "run") {
                run.status = "running";
                run.payload = { ...run.payload, error: null };
                await this.coordinator.save("runs", run, connection);
              }
            }
          }
        }
      }
      if (entry.payload.kind === "intake" && action === "retry")
        await this.coordinator.put(
          "outbox",
          identity("retry-event", target, randomUUID()),
          { kind: "outbox", topic: "events", message: entry.payload.envelope },
          "pending",
          connection,
        );
      if (entry.payload.kind === "poison" && action === "retry")
        throw new Error(
          "Malformed transport records must be corrected at their producer; they cannot be replayed as trusted events",
        );
      await this.coordinator.save(
        job ? "jobs" : run ? "runs" : recovery ? "recoveries" : "inbox",
        entry,
        connection,
      );
      await this.coordinator.put(
        "actions",
        randomUUID(),
        { kind: "action", actor, reason, action, target },
        "completed",
        connection,
      );
    });
  }
}
