import { createHash } from "node:crypto";
import type {
  HookPlan,
  Schema,
  Plan,
  Row,
  Json,
  TrustedContext,
} from "./persistence.types";
import type { MongoPersistenceRuntime } from "./mongodb.runtime";
import { json, row, stable, changeInput } from "./values.runtime";
export interface ChangeReaction {
  id: string;
  schema: Schema;
  hook: HookPlan;
}
interface Checkpoint {
  _id: string;
  digest: string;
  token: Row;
  status: "active" | "parked";
  error: string | null;
}
interface HookJob {
  id: string;
  operation: string;
  digest: string;
  input: Row;
  principal: string | null;
  origin: Row;
  status: "pending" | "completed" | "parked";
  error?: string;
}
export interface HookAuthorization {
  resolve(
    principal: string | null,
    origin: Row,
    operation: string,
  ): Promise<TrustedContext>;
}
/** Checkpoints advance only in the same participant transaction as durable reaction jobs. */
export class MongoChangeReactions {
  constructor(readonly runtime: MongoPersistenceRuntime) {}
  digest(reaction: ChangeReaction): string {
    return createHash("sha256")
      .update(stable(json(reaction)))
      .digest("hex");
  }
  collection(reaction: ChangeReaction): string {
    const name = this.runtime.collections.get(reaction.schema.id);
    if (!name) throw new Error("Reaction collection mapping is missing");
    return name;
  }
  async initialize(reaction: ChangeReaction): Promise<void> {
    const definition = reaction.hook.definition;
    if (
      definition.coverage !== "all-writes" ||
      definition.timing !== "after-commit"
    )
      throw new Error(
        "MongoDB change reactions require all-write after-commit semantics",
      );
    await this.runtime.database
      .collection<HookJob>("_dryv_hook_jobs")
      .createIndex({ id: 1 }, { unique: true, name: "dryv_hook_identity" });
    const ledger =
      this.runtime.database.collection<Checkpoint>("_dryv_reactions");
    const prior = await ledger.findOne({ _id: reaction.id });
    if (prior) {
      if (prior.digest !== this.digest(reaction) || prior.status !== "active")
        throw new Error("Reaction checkpoint requires authorized intervention");
      return;
    }
    const name = this.collection(reaction);
    await this.runtime.database.command({
      collMod: name,
      changeStreamPreAndPostImages: { enabled: true },
    });
    const stream = this.runtime.database
      .collection(name)
      .watch([], { maxAwaitTimeMS: 100 });
    try {
      await stream.tryNext();
      const token = stream.resumeToken;
      if (token === null) throw new Error("Missing initial resume token");
      await ledger.insertOne({
        _id: reaction.id,
        digest: this.digest(reaction),
        token: row(json(token)),
        status: "active",
        error: null,
      });
    } finally {
      await stream.close();
    }
  }
  /** Resume the retained token only; history loss requires a reviewed data recovery. */
  async resume(
    reaction: ChangeReaction,
    authorize: (identity: string) => Promise<boolean>,
  ): Promise<void> {
    if (!(await authorize(reaction.id)))
      throw new Error("Operator authorization required");
    const ledger =
      this.runtime.database.collection<Checkpoint>("_dryv_reactions");
    const previous = await ledger.findOne({ _id: reaction.id });
    if (!previous || previous.digest !== this.digest(reaction))
      throw new Error("Pinned reaction definition is unavailable");
    await ledger.updateOne(
      { _id: reaction.id, digest: previous.digest, status: "parked" },
      { $set: { status: "active", error: null } },
    );
  }
  async poll(reaction: ChangeReaction, limit = 100): Promise<number> {
    const ledger =
      this.runtime.database.collection<Checkpoint>("_dryv_reactions");
    const checkpoint = await ledger.findOne({ _id: reaction.id });
    if (
      !checkpoint ||
      checkpoint.status !== "active" ||
      checkpoint.digest !== this.digest(reaction)
    )
      throw new Error(
        "Reaction must be initialized with its pinned definition",
      );
    const stream = this.runtime.database
      .collection(this.collection(reaction))
      .watch([], {
        resumeAfter: checkpoint.token,
        fullDocument: "required",
        fullDocumentBeforeChange: "required",
        maxAwaitTimeMS: 100,
      });
    let processed = 0;
    try {
      while (processed < limit) {
        const change = await stream.tryNext();
        if (!change) break;
        const token = row(json(change._id));
        // A replacement is an authored update, including writes outside Dryv.
        const event =
          change.operationType === "replace" ? "update" : change.operationType;
        const session = this.runtime.client.startSession();
        try {
          session.startTransaction({
            readConcern: { level: "snapshot" },
            writeConcern: { w: "majority" },
          });
          const current = await ledger.findOne(
            { _id: reaction.id },
            { session },
          );
          if (!current || stable(current.token) !== stable(checkpoint.token))
            throw new Error("Concurrent reaction checkpoint changed");
          if (event === reaction.hook.definition.event) {
            const decode = (raw: unknown): Row | null => {
              if (raw === null || raw === undefined) return null;
              if (typeof raw !== "object")
                throw new Error("Invalid change document");
              const { _id, ...fields } = raw as {
                _id?: unknown;
                [key: string]: unknown;
              };
              const parsed = row(json(fields));
              return Object.fromEntries(
                reaction.schema.fields
                  .filter((field) => parsed[field.column] !== undefined)
                  .map((field) => [field.name, parsed[field.column]!]),
              );
            };
            const previous =
              change.operationType === "update" ||
              change.operationType === "replace" ||
              change.operationType === "delete"
                ? decode(change.fullDocumentBeforeChange)
                : null;
            const next =
              change.operationType === "insert" ||
              change.operationType === "update" ||
              change.operationType === "replace"
                ? decode(change.fullDocument)
                : null;
            const identity = createHash("sha256")
              .update(stable({ reaction: reaction.id, token }))
              .digest("hex");
            const operation = reaction.hook.operation;
            const job: HookJob = {
              id: identity,
              operation: operation.operation,
              digest: createHash("sha256")
                .update(stable(json(operation)))
                .digest("hex"),
              input: changeInput(
                reaction.hook.definition.inputs,
                previous,
                next,
                identity,
              ),
              principal: null,
              origin: { reaction: reaction.id },
              status: "pending",
            };
            await this.runtime.database
              .collection<HookJob>("_dryv_hook_jobs")
              .updateOne(
                { id: identity },
                { $setOnInsert: job },
                { session, upsert: true },
              );
          }
          await ledger.updateOne(
            { _id: reaction.id },
            { $set: { token } },
            { session },
          );
          await session.commitTransaction();
          checkpoint.token = token;
          processed++;
        } catch (error) {
          if (session.inTransaction()) await session.abortTransaction();
          throw error;
        } finally {
          await session.endSession();
        }
      }
      return processed;
    } catch (error) {
      await ledger.updateOne(
        { _id: reaction.id },
        {
          $set: {
            status: "parked",
            error:
              error instanceof Error ? error.message : "change_stream_failed",
          },
        },
      );
      throw error;
    } finally {
      await stream.close();
    }
  }
}
/** Fresh authorization and pinned definitions precede stable-receipt replay. */
export async function drainMongoHookJobs(
  runtime: MongoPersistenceRuntime,
  plans: ReadonlyMap<string, Plan>,
  authorization: HookAuthorization,
  limit = 100,
): Promise<number> {
  const jobs = runtime.database.collection<HookJob>("_dryv_hook_jobs");
  let completed = 0;
  for (const job of await jobs
    .find({ status: "pending" })
    .limit(limit)
    .toArray()) {
    try {
      const plan = plans.get(job.digest);
      if (!plan || plan.operation !== job.operation)
        throw new Error("Pinned reaction operation is unavailable");
      const context = await authorization.resolve(
        job.principal,
        job.origin,
        job.operation,
      );
      await runtime.execute(plan, job.input, context, {
        key: "hook:" + job.id,
      });
      await jobs.updateOne({ id: job.id }, { $set: { status: "completed" } });
      completed++;
    } catch (error) {
      await jobs.updateOne(
        { id: job.id },
        {
          $set: {
            status: "parked",
            error: error instanceof Error ? error.message : "reaction_failed",
          },
        },
      );
    }
  }
  return completed;
}

export async function retryMongoHookJob(
  runtime: MongoPersistenceRuntime,
  id: string,
  authorize: (identity: string) => Promise<boolean>,
): Promise<void> {
  if (!(await authorize(id)))
    throw new Error("Operator authorization required");
  await runtime.database
    .collection<HookJob>("_dryv_hook_jobs")
    .updateOne(
      { id, status: "parked" },
      { $set: { status: "pending" }, $unset: { error: "" } },
    );
}
