import type { DurableExecution } from "./execution.runtime";
import { canonical, identity } from "./execution.codec";
import type {
  Entry,
  Job,
  Json,
  QueryConnection,
  Recovery,
  Run,
  Token,
  StepCompensation,
} from "./execution.types";
interface Candidate {
  token: Entry<Token>;
  run: Entry<Run>;
  compensation: StepCompensation | null;
  effect: boolean;
}
export class WorkflowRecovery {
  constructor(readonly host: DurableExecution) {}
  get ledger() {
    return this.host.coordinator;
  }
  async begin(
    runId: string,
    trigger: Recovery["trigger"],
    connection: QueryConnection,
    fork: string | null = null,
    winner: string | null = null,
  ): Promise<void> {
    const run = await this.ledger.get("runs", runId, connection, true);
    if (run?.payload.kind !== "run") throw new Error("Recovery run missing");
    const id = identity("recovery", runId, trigger, fork ?? "root");
    await this.ledger.put(
      "recoveries",
      id,
      {
        kind: "recovery",
        run: runId,
        trigger,
        fork,
        winner,
        done: [],
        uncompensated: [],
        pending_job: null,
        error: null,
      },
      "running",
      connection,
    );
    if (trigger !== "race") {
      run.status = "compensating";
      await this.ledger.save("runs", run, connection);
    }
  }
  async tree(runId: string, connection: QueryConnection): Promise<Candidate[]> {
    const result: Candidate[] = [];
    const pending = [runId];
    const visited = new Set<string>();
    while (pending.length) {
      const id = pending.pop()!;
      if (visited.has(id)) throw new Error("Cyclic recovery run tree");
      visited.add(id);
      const runEntry = await this.ledger.get("runs", id, connection);
      if (runEntry?.payload.kind !== "run")
        throw new Error("Recovery run missing");
      const run = { ...runEntry, payload: runEntry.payload };
      const definition = await this.host.scheduler.definition(run.payload);
      const tokens = await this.ledger.rows(
        connection,
        `SELECT * FROM ${this.ledger.table("tokens")} WHERE ${this.ledger.scope()} AND scope=$1 ORDER BY created DESC,id DESC`,
        [id],
      );
      for (const entry of tokens) {
        if (entry.payload.kind !== "token") continue;
        const token = { ...entry, payload: entry.payload };
        const step = definition.steps[token.payload.step];
        if (step?.kind === "operation") {
          const op = await this.host.operation(
            run.payload.plan_digest,
            step.operation.$ref,
          );
          result.push({
            token,
            run,
            compensation: step.compensation ?? null,
            effect:
              op.external ||
              !!op.persistence?.write ||
              !!op.persistence?.custom?.writes.length ||
              (!!op.persistence?.atomic && !op.persistence.atomic.read_only),
          });
        } else if (step?.kind === "workflow") {
          const child = await this.ledger.get(
            "runs",
            identity(token.id, "nested"),
            connection,
          );
          if (child?.payload.kind === "run") {
            if (step.compensation && child.status === "completed") {
              token.payload = {
                ...token.payload,
                history: {
                  ...token.payload.history,
                  [token.payload.step]: child.payload.outputs ?? [],
                },
              };
              result.push({
                token,
                run,
                compensation: step.compensation,
                effect: true,
              });
            } else pending.push(child.id);
          }
        }
      }
    }
    return result.sort(
      (left, right) =>
        right.token.created.localeCompare(left.token.created) ||
        right.token.id.localeCompare(left.token.id),
    );
  }
  async inScope(
    token: Token,
    recovery: Recovery,
    connection: QueryConnection,
  ): Promise<boolean> {
    if (recovery.fork === null) return true;
    let current = token;
    const visited = new Set<string>();
    while (true) {
      const frame = current.frames.find((item) => item.id === recovery.fork);
      if (frame) return frame.branch !== recovery.winner;
      if (visited.has(current.run)) throw new Error("Cyclic recovery ancestry");
      visited.add(current.run);
      const run = await this.ledger.get("runs", current.run, connection);
      if (run?.payload.kind !== "run" || !run.payload.parent_token)
        return false;
      const parent = await this.ledger.get(
        "tokens",
        run.payload.parent_token,
        connection,
      );
      if (parent?.payload.kind !== "token")
        throw new Error("Recovery parent missing");
      current = parent.payload;
    }
  }
  async finish(job: Entry<Job>, connection: QueryConnection): Promise<boolean> {
    if (!job.payload.recovery) return false;
    const entry = await this.ledger.get(
      "recoveries",
      job.payload.recovery,
      connection,
      true,
    );
    if (entry?.payload.kind !== "recovery" || !job.payload.undo_token)
      throw new Error("Compensation identity missing");
    const token = await this.ledger.get(
      "tokens",
      job.payload.undo_token,
      connection,
      true,
    );
    if (token?.payload.kind !== "token")
      throw new Error("Compensated token missing");
    token.payload = { ...token.payload, compensated: true };
    await this.ledger.save("tokens", token, connection);
    entry.payload = {
      ...entry.payload,
      done: [...new Set([...entry.payload.done, job.payload.undo_token])],
      pending_job: null,
      error: null,
    };
    entry.status = "running";
    await this.ledger.save("recoveries", entry, connection);
    return true;
  }
  async parked(job: Job, connection: QueryConnection): Promise<void> {
    if (!job.recovery) return;
    const entry = await this.ledger.get(
      "recoveries",
      job.recovery,
      connection,
      true,
    );
    if (entry?.payload.kind !== "recovery") throw new Error("Recovery missing");
    entry.status = "parked";
    entry.payload = { ...entry.payload, error: "compensation_failed" };
    await this.ledger.save("recoveries", entry, connection);
  }
  async reconcile(limit: number): Promise<void> {
    for (const candidate of await this.ledger.list(
      "recoveries",
      ["running"],
      limit,
    ))
      await this.ledger.transaction(async (connection) => {
        if (candidate.payload.kind !== "recovery") return;
        await this.host.scheduler.lock(candidate.payload.run, connection);
        const current = await this.ledger.get(
          "recoveries",
          candidate.id,
          connection,
          true,
        );
        if (
          current?.payload.kind !== "recovery" ||
          current.status !== "running"
        )
          return;
        const recovery = current.payload;
        const nodes = await this.tree(recovery.run, connection);
        const selected: Candidate[] = [];
        // Reconcile every started effect before any undo, including effects that committed before checkpointing.
        for (const node of nodes) {
          if (!(await this.inScope(node.token.payload, recovery, connection)))
            continue;
          const jobs = await this.ledger.rows(
            connection,
            `SELECT * FROM ${this.ledger.table("jobs")} WHERE ${this.ledger.scope()} AND scope=$1`,
            [node.token.id],
          );
          let committed =
            jobs.length === 0 &&
            node.token.payload.history[node.token.payload.step] !== undefined;
          for (const job of jobs) {
            if (job.payload.kind !== "job" || job.payload.recovery) continue;
            const op = await this.host.operation(
              job.payload.plan_digest,
              job.payload.target,
            );
            const receipt = await this.host.participantReceipt(op, job.id);
            if (
              job.status === "parked" &&
              job.payload.error === "unknown_effect_outcome" &&
              (receipt?.payload.kind !== "receipt" ||
                receipt.status !== "completed")
            ) {
              current.status = "parked";
              current.payload = {
                ...recovery,
                pending_job: job.id,
                error: "unknown_effect_outcome",
              };
              await this.ledger.save("recoveries", current, connection);
              return;
            }
            if (job.status === "running") {
              if (
                job.lease_until !== null &&
                Date.parse(job.lease_until) >
                  Date.parse(await this.ledger.after(0, connection))
              )
                return;
              if (
                receipt?.payload.kind !== "receipt" ||
                receipt.status !== "completed"
              ) {
                job.status = "parked";
                job.payload = {
                  ...job.payload,
                  error: "unknown_effect_outcome",
                };
                job.lease = null;
                job.lease_until = null;
                await this.ledger.save("jobs", job, connection);
                current.status = "parked";
                current.payload = {
                  ...recovery,
                  pending_job: job.id,
                  error: "unknown_effect_outcome",
                };
                await this.ledger.save("recoveries", current, connection);
                return;
              }
              job.status = "completed";
              job.payload = { ...job.payload, result: receipt.payload.result };
              job.lease = null;
              job.lease_until = null;
              await this.ledger.save("jobs", job, connection);
            }
            if (
              receipt?.payload.kind === "receipt" &&
              receipt.status === "completed"
            ) {
              node.token.payload = {
                ...node.token.payload,
                history: {
                  ...node.token.payload.history,
                  [node.token.payload.step]: [receipt.payload.result],
                },
              };
              committed = true;
            }
          }
          if (committed) selected.push(node);
        }
        for (const node of selected) {
          if (recovery.done.includes(node.token.id)) continue;
          if (node.token.payload.compensated) {
            recovery.done.push(node.token.id);
            continue;
          }
          if (
            node.token.payload.compensation_recovery &&
            node.token.payload.compensation_recovery !== current.id
          )
            return;
          if (!node.compensation) {
            if (node.effect) recovery.uncompensated.push(node.token.id);
            recovery.done.push(node.token.id);
            continue;
          }
          const op = await this.host.operation(
            node.run.payload.plan_digest,
            node.compensation.operation.$ref,
          );
          const args: Json[] = [];
          for (const binding of node.compensation.inputs)
            args[binding.target] = this.host.scheduler.value(
              binding.source,
              node.run.payload,
              node.token.payload,
            );
          let input: Json;
          if (op.schema_input) {
            if (args.length !== 1 || args[0] === undefined)
              throw new Error("Compensation schema input missing");
            input = args[0];
          } else {
            const fields: { [key: string]: Json } = Object.create(null);
            for (const [index, name] of op.input_names.entries()) {
              if (args[index] === undefined)
                throw new Error("Compensation input missing");
              fields[name] = args[index]!;
            }
            input = fields;
          }
          this.host.codec.value(op.input_schema, input);
          const key = identity(current.id, node.token.id, "undo");
          const prior = await this.ledger.get("jobs", key, connection);
          if (prior?.status === "completed") {
            recovery.done.push(node.token.id);
            continue;
          }
          if (prior?.status === "parked") {
            current.status = "parked";
            current.payload = {
              ...recovery,
              pending_job: key,
              error: "compensation_failed",
            };
            await this.ledger.save("recoveries", current, connection);
            return;
          }
          const owned = await this.ledger.get(
            "tokens",
            node.token.id,
            connection,
            true,
          );
          if (owned?.payload.kind !== "token")
            throw new Error("Compensation token missing");
          owned.payload = {
            ...owned.payload,
            compensation_recovery: current.id,
          };
          await this.ledger.save("tokens", owned, connection);
          await this.ledger.put(
            "jobs",
            key,
            {
              kind: "job",
              target: op.id,
              input,
              input_hash: identity(
                op.id,
                canonical(input),
                canonical({
                  principal: node.run.payload.origin.principal,
                  attributes: node.run.payload.origin.attributes,
                }),
              ),
              origin: node.run.payload.origin,
              plan_digest: node.run.payload.plan_digest,
              token: null,
              recovery: current.id,
              undo_token: node.token.id,
              attempts: 0,
              result: null,
              error: null,
            },
            "pending",
            connection,
          );
          await this.ledger.put(
            "outbox",
            identity("command", key),
            { kind: "outbox", topic: "commands", message: key },
            "pending",
            connection,
          );
          current.payload = { ...recovery, pending_job: key };
          await this.ledger.save("recoveries", current, connection);
          return;
        }
        current.status = "completed";
        current.payload = { ...recovery, pending_job: null, error: null };
        await this.ledger.save("recoveries", current, connection);
        if (recovery.trigger !== "race") {
          const run = await this.ledger.get(
            "runs",
            recovery.run,
            connection,
            true,
          );
          if (run?.payload.kind !== "run")
            throw new Error("Recovery run missing");
          run.status = recovery.uncompensated.length
            ? "partially-compensated"
            : "compensated";
          await this.ledger.save("runs", run, connection);
          if (run.payload.parent_token)
            await this.host.scheduler.park(
              run.payload.parent_token,
              connection,
            );
        }
      });
  }
}
