import {
  PersistenceFailure,
  transactionConflict,
} from "#dryv-persistence/persistence.runtime";
import { identity, ExecutionContractError } from "./execution.codec";
import type { DurableExecution } from "./execution.runtime";
import type {
  Entry,
  Job,
  Outbox,
  RedisCommands,
  WorkerOptions,
} from "./execution.types";
interface Message {
  id: string;
  body: string;
}
function messages(raw: unknown): Message[] {
  if (!Array.isArray(raw)) throw new Error("Invalid Redis stream entries");
  return raw.map((item: unknown) => {
    if (
      !Array.isArray(item) ||
      typeof item[0] !== "string" ||
      !Array.isArray(item[1])
    )
      throw new Error("Invalid Redis stream entry");
    const values: unknown[] = item[1];
    if (
      values.length !== 2 ||
      values[0] !== "body" ||
      typeof values[1] !== "string"
    )
      throw new Error("Invalid execution message fields");
    return { id: item[0], body: values[1] };
  });
}
export class ExecutionWorker {
  private readonly recoveryCursors = new Map<string, string>();
  constructor(
    readonly runtime: DurableExecution,
    readonly redis: RedisCommands,
    readonly options: WorkerOptions,
  ) {
    if (
      !options.prefix ||
      !options.group ||
      !options.consumer ||
      ![
        options.heartbeatSeconds,
        options.leaseSeconds,
        options.receiptSeconds,
        options.pollMilliseconds,
      ].every(Number.isFinite) ||
      options.heartbeatSeconds <= 0 ||
      options.leaseSeconds <= options.heartbeatSeconds * 2 ||
      options.receiptSeconds <= 0 ||
      !Number.isSafeInteger(options.batchSize) ||
      options.batchSize <= 0 ||
      options.pollMilliseconds <= 0
    )
      throw new Error("Explicit valid worker configuration required");
  }
  stream(topic: "events" | "commands") {
    return `${this.options.prefix}:${this.runtime.coordinator.application}:${topic}`;
  }
  async setup(): Promise<void> {
    for (const topic of ["events", "commands"] as const)
      try {
        await this.redis.command([
          "XGROUP",
          "CREATE",
          this.stream(topic),
          this.options.group,
          "0",
          "MKSTREAM",
        ]);
      } catch (error) {
        if (!(error instanceof Error) || !error.message.includes("BUSYGROUP"))
          throw error;
      }
  }
  async relayOnce(limit = this.options.batchSize): Promise<number> {
    let count = 0;
    for (const ledger of this.runtime.ledgers.values()) {
      const published: string[] = [];
      for (let index = 0; index < limit; index++) {
        const entry = await ledger.claim(
          "outbox",
          null,
          this.options.leaseSeconds,
          published,
        );
        if (!entry) break;
        published.push(entry.id);
        if (entry.payload.kind !== "outbox")
          throw new Error("Invalid outbox record");
        const message = entry.payload.message;
        const received =
          entry.payload.topic === "events" && typeof message !== "string"
            ? await this.runtime.coordinator.get("inbox", message.id)
            : typeof message === "string"
              ? await this.runtime.coordinator.get("jobs", message)
              : undefined;
        if (
          received &&
          (entry.payload.topic === "events" ||
            ["completed", "parked", "cancelled"].includes(received.status))
        ) {
          entry.status = "completed";
          entry.lease = null;
          entry.lease_until = null;
          await ledger.save("outbox", entry);
          continue;
        }
        try {
          const body = JSON.stringify({
            id: entry.id,
            source: ledger.namespace,
            record: entry.payload,
          });
          const result = await this.redis.command([
            "XADD",
            this.stream(entry.payload.topic),
            "*",
            "body",
            body,
          ]);
          if (typeof result !== "string")
            throw new Error("Invalid Redis XADD response");
          count++;
          entry.status = "pending";
          entry.due = await ledger.after(this.options.receiptSeconds);
          entry.lease = null;
          entry.lease_until = null;
          await ledger.save("outbox", entry);
        } catch (error) {
          entry.status = "pending";
          entry.due = await ledger.after(this.options.pollMilliseconds / 1000);
          entry.lease = null;
          entry.lease_until = null;
          await ledger.save("outbox", entry);
          throw error;
        }
      }
    }
    for (const [store, participant] of this.runtime.participants)
      await participant.relay(async (envelope) => {
        const body = JSON.stringify({
          id: envelope.id,
          source: store,
          record: { kind: "outbox", topic: "events", message: envelope },
        });
        await this.redis.command([
          "XADD",
          this.stream("events"),
          "*",
          "body",
          body,
        ]);
        count++;
      }, limit);
    return count;
  }
  async consumeOnce(topic: "events" | "commands"): Promise<number> {
    const stream = this.stream(topic);
    const reclaimed: unknown = await this.redis.command([
      "XAUTOCLAIM",
      stream,
      this.options.group,
      this.options.consumer,
      String(this.options.leaseSeconds * 1000),
      this.recoveryCursors.get(stream) ?? "0-0",
      "COUNT",
      String(this.options.batchSize),
    ]);
    if (!Array.isArray(reclaimed) || typeof reclaimed[0] !== "string")
      throw new Error("Invalid Redis pending recovery reply");
    this.recoveryCursors.set(stream, reclaimed[0]);
    let batch = messages(reclaimed[1]);
    if (!batch.length) {
      const fresh: unknown = await this.redis.command([
        "XREADGROUP",
        "GROUP",
        this.options.group,
        this.options.consumer,
        "COUNT",
        String(this.options.batchSize),
        "BLOCK",
        String(Math.max(1, this.options.pollMilliseconds)),
        "STREAMS",
        stream,
        ">",
      ]);
      if (fresh === null) return 0;
      if (Array.isArray(fresh)) {
        if (
          fresh.length !== 1 ||
          !Array.isArray(fresh[0]) ||
          fresh[0][0] !== stream
        )
          throw new Error("Invalid Redis group reply");
        batch = messages(fresh[0][1]);
      } else if (
        typeof fresh === "object" &&
        Object.keys(fresh).length === 1 &&
        Object.hasOwn(fresh, stream)
      ) {
        batch = messages(Reflect.get(fresh, stream));
      } else throw new Error("Invalid Redis group reply");
    }
    for (const message of batch) {
      let record: Outbox | undefined;
      try {
        const raw: unknown = JSON.parse(message.body);
        if (raw === null || typeof raw !== "object" || !("record" in raw))
          throw new Error("Malformed execution transport envelope");
        const decoded = this.runtime.codec.record(raw.record);
        if (
          decoded.kind !== "outbox" ||
          decoded.topic !== topic ||
          (topic === "events"
            ? typeof decoded.message === "string"
            : typeof decoded.message !== "string")
        )
          throw new Error("Transport topic mismatch");
        record = decoded;
      } catch {
        await this.runtime.coordinator.put(
          "inbox",
          identity("poison", stream, message.id),
          {
            kind: "poison",
            message: message.body.slice(0, 65536).replaceAll("\0", "\\0"),
            error: "invalid_execution_envelope",
          },
          "parked",
        );
      }
      // Operational failures stay pending in Redis and PostgreSQL; never quarantine them as bad input.
      if (record) {
        if (typeof record.message !== "string") {
          try {
            await this.runtime.scheduler.intake(record.message);
          } catch (error) {
            if (!(error instanceof ExecutionContractError)) throw error;
            const parked = await this.runtime.coordinator.put(
              "inbox",
              record.message.id,
              {
                kind: "intake",
                envelope: record.message,
                error: "event_contract_invalid",
              },
              "parked",
            );
            if (!parked)
              await this.runtime.coordinator.put(
                "inbox",
                identity("event-rejected", stream, message.id),
                {
                  kind: "poison",
                  message: message.body.slice(0, 65536).replaceAll("\0", "\\0"),
                  error: "event_contract_conflict",
                },
                "parked",
              );
          }
        } else await this.executeJob(record.message);
      }
      const ack = await this.redis.command([
        "XACK",
        stream,
        this.options.group,
        message.id,
      ]);
      if (typeof ack !== "number")
        throw new Error("Invalid Redis acknowledgement");
    }
    return batch.length;
  }
  async executeJob(id: string): Promise<void> {
    const claimed = await this.runtime.coordinator.claim(
      "jobs",
      id,
      this.options.leaseSeconds,
    );
    if (!claimed) return;
    if (claimed.payload.kind !== "job") throw new Error("Invalid job");
    const job: Entry<Job> = { ...claimed, payload: claimed.payload };
    const lease = job.lease;
    if (!lease) throw new Error("Claim lacks fencing token");
    if (job.payload.token && !job.payload.reconciling) {
      const token = await this.runtime.coordinator.get(
        "tokens",
        job.payload.token,
      );
      if (
        token?.payload.kind !== "token" ||
        !(await this.runtime.scheduler.live(token.payload))
      ) {
        job.status = "cancelled";
        job.lease = null;
        job.lease_until = null;
        await this.runtime.coordinator.save("jobs", job);
        return;
      }
    }
    const operation = await this.runtime.operation(
      job.payload.plan_digest,
      job.payload.target,
    );
    const controller = new AbortController();
    let leaseLost = false;
    const heartbeat = setInterval(() => {
      void this.runtime.coordinator
        .heartbeat("jobs", id, lease, this.options.leaseSeconds)
        .then((valid) => {
          if (!valid) {
            leaseLost = true;
            controller.abort();
          }
        })
        .catch(() => {
          leaseLost = true;
          controller.abort();
        });
    }, this.options.heartbeatSeconds * 1000);
    let timeout: ReturnType<typeof setTimeout> | undefined;
    try {
      const receipt = await this.runtime.participantReceipt(operation, id);
      if (
        receipt?.status !== "completed" &&
        job.payload.attempts >= operation.max_attempts
      )
        throw new Error("execution_attempts_exhausted");
      // A committed receipt permits recovery beyond the effect budget; failed finalization still parks.
      job.payload = { ...job.payload, attempts: job.payload.attempts + 1 };
      if (!(await this.runtime.coordinator.save("jobs", job))) return;
      const execution = this.runtime.perform(job, controller.signal);
      const result =
        operation.timeout === null
          ? await execution
          : await Promise.race([
              execution,
              new Promise<never>((_, reject) => {
                timeout = setTimeout(() => {
                  controller.abort();
                  reject(new Error("execution_timeout"));
                }, operation.timeout! * 1000);
              }),
            ]);
      if (leaseLost) return;
      await this.runtime.coordinator.transaction(async (connection) => {
        const token = job.payload.token
          ? await this.runtime.coordinator.get(
              "tokens",
              job.payload.token,
              connection,
            )
          : undefined;
        if (token?.payload.kind === "token") {
          await this.runtime.scheduler.lock(token.payload.run, connection);
          await this.runtime.coordinator.get(
            "runs",
            token.payload.run,
            connection,
            true,
          );
        }
        if (job.payload.recovery) {
          const recovery = await this.runtime.coordinator.get(
            "recoveries",
            job.payload.recovery,
            connection,
          );
          if (recovery?.payload.kind === "recovery")
            await this.runtime.scheduler.lock(recovery.payload.run, connection);
        }
        const current = await this.runtime.coordinator.get(
          "jobs",
          id,
          connection,
          true,
        );
        if (
          current?.payload.kind !== "job" ||
          current.lease !== lease ||
          current.status !== "running"
        )
          return;
        current.payload = { ...current.payload, result, error: null };
        current.status = "completed";
        current.lease = null;
        current.lease_until = null;
        await this.runtime.scheduler.finish(
          { ...current, payload: current.payload },
          result,
          connection,
        );
        if (!(await this.runtime.coordinator.save("jobs", current, connection)))
          throw new Error("Completion fence lost");
      });
    } catch (error) {
      if (leaseLost) return;
      await this.runtime.coordinator.transaction(async (connection) => {
        if (job.payload.token) {
          const token = await this.runtime.coordinator.get(
            "tokens",
            job.payload.token,
            connection,
          );
          if (token?.payload.kind === "token")
            await this.runtime.scheduler.lock(token.payload.run, connection);
        }
        if (job.payload.recovery) {
          const recovery = await this.runtime.coordinator.get(
            "recoveries",
            job.payload.recovery,
            connection,
          );
          if (recovery?.payload.kind === "recovery")
            await this.runtime.scheduler.lock(recovery.payload.run, connection);
        }
        const current = await this.runtime.coordinator.get(
          "jobs",
          id,
          connection,
          true,
        );
        if (
          current?.payload.kind !== "job" ||
          current.lease !== lease ||
          current.status !== "running"
        )
          return;
        const attempts = current.payload.attempts;
        current.payload = {
          ...current.payload,
          attempts,
          error: current.payload.reconciling
            ? "unknown_effect_outcome"
            : "execution_failed",
        };
        let retryable = true;
        if (operation.persistence?.atomic) {
          const receipt = await this.runtime.participantReceipt(operation, id);
          retryable =
            transactionConflict(error) ||
            (!!operation.persistence.store &&
              this.runtime.participants
                .get(operation.persistence.store)
                ?.retryable(error) === true) ||
            (receipt?.status === "completed" &&
              !(error instanceof PersistenceFailure));
        }
        current.status =
          attempts >= operation.max_attempts || !retryable
            ? "parked"
            : "pending";
        current.due = await this.runtime.coordinator.after(
          operation.backoff,
          connection,
        );
        current.lease = null;
        current.lease_until = null;
        await this.runtime.coordinator.save("jobs", current, connection);
        if (current.status === "parked" && current.payload.recovery)
          await this.runtime.scheduler.recovery.parked(
            current.payload,
            connection,
          );
        if (current.status === "parked" && current.payload.token)
          await this.runtime.scheduler.park(current.payload.token, connection);
      });
    } finally {
      clearInterval(heartbeat);
      if (timeout !== undefined) clearTimeout(timeout);
    }
  }
  async tick(): Promise<void> {
    await this.runtime.scheduler.reconcile(this.options.batchSize);
    await this.relayOnce();
    await this.consumeOnce("events");
    await this.consumeOnce("commands");
  }
  async run(signal: AbortSignal): Promise<void> {
    await this.setup();
    while (!signal.aborted) {
      await this.tick();
    }
  }
}
