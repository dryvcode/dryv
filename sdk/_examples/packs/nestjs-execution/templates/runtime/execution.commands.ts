import type { DurableExecution } from "./execution.runtime";
import type { ExecutionWorker } from "./execution.worker";
import type { Entry } from "./execution.types";
export type ExecutionCommand =
  | { kind: "work"; signal: AbortSignal }
  | { kind: "status"; id: string }
  | { kind: "retry" | "cancel"; id: string; reason: string };
/** Call from an application-owned CLI bootstrap with explicit credentials/adapters. */
export async function executionCommand(
  runtime: DurableExecution,
  worker: ExecutionWorker,
  command: ExecutionCommand,
): Promise<Entry | null> {
  switch (command.kind) {
    case "work":
      await worker.run(command.signal);
      return null;
    case "status":
      return (
        (await runtime.coordinator.get("jobs", command.id)) ??
        (await runtime.coordinator.get("runs", command.id)) ??
        (await runtime.coordinator.get("inbox", command.id)) ??
        (await runtime.coordinator.get("recoveries", command.id)) ??
        null
      );
    default:
      await runtime.action(command.kind, command.id, command.reason);
      return null;
  }
}
export interface ExecutionMetric {
  store: string;
  table: "jobs" | "runs" | "outbox";
  status: string;
  count: number;
  oldest: string;
}
/** Counts are database aggregates, never truncated samples. */
export async function executionMetrics(
  runtime: DurableExecution,
): Promise<ExecutionMetric[]> {
  const result: ExecutionMetric[] = [];
  for (const [store, ledger] of runtime.ledgers)
    for (const table of (ledger === runtime.coordinator
      ? ["jobs", "runs", "outbox"]
      : ["outbox"]) as ("jobs" | "runs" | "outbox")[]) {
      const raw: unknown = await ledger.connection.query(
        `SELECT status,count(*)::text AS count,min(created) AS oldest FROM ${ledger.table(table)} WHERE ${ledger.scope()} GROUP BY status`,
      );
      if (!Array.isArray(raw)) throw new Error("Invalid execution metric rows");
      for (const row of raw) {
        if (
          row === null ||
          typeof row !== "object" ||
          !("status" in row) ||
          typeof row.status !== "string" ||
          !("count" in row) ||
          typeof row.count !== "string" ||
          !("oldest" in row)
        )
          throw new Error("Invalid execution metric");
        const count = Number(row.count);
        if (!Number.isSafeInteger(count) || count < 0)
          throw new Error("Metric count exceeds safe integer range");
        const oldest =
          row.oldest instanceof Date ? row.oldest.toISOString() : row.oldest;
        if (typeof oldest !== "string")
          throw new Error("Invalid metric timestamp");
        result.push({ store, table, status: row.status, count, oldest });
      }
    }
  return result;
}
/** Only acknowledged transport copies are disposable. Receipts/plans/inbox remain recovery authorities. */
export async function pruneAcknowledgedOutbox(
  runtime: DurableExecution,
  olderThan: string,
): Promise<void> {
  if (
    !Number.isFinite(Date.parse(olderThan)) ||
    Date.parse(olderThan) >= Date.now()
  )
    throw new Error("Retention cutoff must be a past timestamp");
  for (const ledger of runtime.ledgers.values())
    await ledger.connection.query(
      `DELETE FROM ${ledger.table("outbox")} WHERE ${ledger.scope()} AND status='completed' AND updated<$1::timestamptz`,
      [olderThan],
    );
}
