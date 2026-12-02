import { MongoServerError, type MongoClient, type Db } from "mongodb";
import { MongoPersistenceRuntime } from "#dryv-mongodb/mongodb.runtime";
import type { CustomOperationHandler } from "#dryv-mongodb/persistence.types";
import type {
  DurableParticipant,
  ParticipantReceipt,
  OperationPlan,
  Json,
  Origin,
  TrustedContext,
  EventEnvelope,
} from "#dryv-execution/execution.types";
import type { OperationEffect } from "#dryv-persistence/persistence.types";
import { validate } from "#dryv-mongodb/transaction.runtime";
interface ReceiptDocument {
  _id: string;
  inputHash: string;
  result: Json;
  invalidates: string[];
}
interface OutboxDocument {
  _id: string;
  event: EventEnvelope;
  status: "pending" | "completed";
}
/** SQL owns the coordinator; this participant owns only native MongoDB sessions and evidence. */
export class MongoExecutionParticipant implements DurableParticipant {
  constructor(
    readonly client: MongoClient,
    readonly database: Db,
    readonly store: string,
    readonly collections: ReadonlyMap<string, string>,
    readonly custom: ReadonlyMap<string, CustomOperationHandler> = new Map(),
    readonly invalidate: (operation: string) => Promise<void> = async () => {},
  ) {}
  retryable(error: unknown): boolean {
    return (
      error instanceof MongoServerError &&
      error.hasErrorLabel("TransientTransactionError")
    );
  }
  async receipt(key: string): Promise<ParticipantReceipt | null> {
    const value = await this.database
      .collection<ReceiptDocument>("_dryv_receipts")
      .findOne({ _id: key });
    return value
      ? {
          input_hash: value.inputHash,
          result: value.result,
          invalidates: value.invalidates,
        }
      : null;
  }
  async execute(
    operation: OperationPlan,
    key: string,
    input: Json,
    origin: Origin,
    context: TrustedContext,
    events: (effects: OperationEffect[]) => Promise<EventEnvelope[]>,
  ): Promise<Json> {
    const plan = operation.persistence;
    if (!plan || plan.store !== this.store)
      throw new Error("MongoDB participant operation store mismatch");
    // The durable worker owns whole-attempt retries; the driver adapter owns uncertain-commit resolution.
    const executionPlan = {
      ...plan,
      retry_attempts: 1,
      required_runtime_features: plan.required_runtime_features.filter(
        (feature) => feature !== "async",
      ),
    };
    const runtime = new MongoPersistenceRuntime(
      this.client,
      this.database,
      this.store,
      this.collections,
      this.custom,
      {
        persist: async (unit, _key, effects) => {
          const root = effects.at(-1);
          if (!root) throw new Error("Participant execution result is missing");
          validate(operation.output_schema, root.result);
          for (const event of await events([...effects]))
            await unit.database
              .collection<OutboxDocument>("_dryv_outbox")
              .updateOne(
                { _id: event.id },
                { $setOnInsert: { _id: event.id, event, status: "pending" } },
                { upsert: true, session: unit.session },
              );
        },
        invalidate: this.invalidate,
      },
    );
    return runtime.execute(
      executionPlan,
      input,
      { ...context, origin: origin.attributes },
      { key, commitAttempts: operation.max_attempts },
    );
  }
  async relay(
    publish: (event: EventEnvelope) => Promise<void>,
    limit: number,
  ): Promise<void> {
    const outbox = this.database.collection<OutboxDocument>("_dryv_outbox");
    for (const item of await outbox
      .find({ status: "pending" })
      .limit(limit)
      .toArray()) {
      await publish(item.event);
      await outbox.updateOne(
        { _id: item._id },
        { $set: { status: "completed" } },
      );
    }
  }
}
