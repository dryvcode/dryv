import { WorkflowRecovery } from "./execution.recovery";
import type { DurableExecution } from "./execution.runtime";
import { path } from "./execution.runtime";
import { canonical, identity, ExecutionContractError } from "./execution.codec";
import type {
  Entry,
  EventEnvelope,
  Fork,
  Json,
  Job,
  Origin,
  QueryConnection,
  Run,
  Step,
  Token,
  Wait,
  Workflow,
  WorkflowSource,
} from "./execution.types";

export class WorkflowScheduler {
  readonly recovery: WorkflowRecovery;
  constructor(readonly host: DurableExecution) {
    this.recovery = new WorkflowRecovery(host);
  }
  get ledger() {
    return this.host.coordinator;
  }
  async lock(runId: string, connection: QueryConnection): Promise<void> {
    let root = runId;
    const seen = new Set<string>();
    while (true) {
      if (seen.has(root)) throw new Error("Cyclic workflow parent chain");
      seen.add(root);
      const run = await this.ledger.get("runs", root, connection);
      if (run?.payload.kind !== "run" || !run.payload.parent_token) break;
      const token = await this.ledger.get(
        "tokens",
        run.payload.parent_token,
        connection,
      );
      if (token?.payload.kind !== "token")
        throw new Error("Missing parent workflow token");
      root = token.payload.run;
    }
    await connection.query("SELECT pg_advisory_xact_lock(hashtext($1))", [
      this.ledger.application + ":" + root,
    ]);
  }
  async park(tokenId: string, connection: QueryConnection): Promise<void> {
    const token = await this.ledger.get("tokens", tokenId, connection, true);
    if (token?.payload.kind !== "token") return;
    if (!(await this.live(token.payload, connection))) {
      token.status = "cancelled";
      await this.ledger.save("tokens", token, connection);
      return;
    }
    token.status = "parked";
    await this.ledger.save("tokens", token, connection);
    const run = await this.ledger.get(
      "runs",
      token.payload.run,
      connection,
      true,
    );
    if (run?.payload.kind !== "run") return;
    if ((await this.definition(run.payload)).on_failure === "compensate") {
      await this.recovery.begin(run.id, "failure", connection);
      return;
    }
    run.status = "parked";
    run.payload = { ...run.payload, error: "step_failed" };
    await this.ledger.save("runs", run, connection);
    if (run.payload.parent_token)
      await this.park(run.payload.parent_token, connection);
  }
  async definition(run: Run): Promise<Workflow> {
    const definition = (await this.host.plan(run.plan_digest)).workflows[
      run.workflow
    ];
    if (!definition) throw new Error("Pinned workflow missing");
    return definition.definition;
  }
  value(source: WorkflowSource, run: Run, token: Token): Json {
    let value: Json | undefined;
    if (source.kind === "workflow-input") value = run.inputs[source.port.index];
    else
      value =
        token.history[source.step.step]?.[
          source.kind === "event-payload" ? 0 : source.index
        ];
    if (value === undefined)
      throw new Error(
        "Workflow source is unavailable in this branch activation",
      );
    return path(value, source.path);
  }
  async live(
    token: Token,
    connection: QueryConnection = this.ledger.connection,
  ): Promise<boolean> {
    const run = await this.ledger.get("runs", token.run, connection);
    if (
      !run ||
      run.status === "cancelled" ||
      [
        "completed",
        "compensating",
        "compensated",
        "partially-compensated",
      ].includes(run.status)
    )
      return false;
    for (const frame of token.frames) {
      const fork = await this.ledger.get("forks", frame.id, connection);
      if (fork?.payload.kind !== "fork")
        throw new Error("Missing fork activation");
      if (fork.payload.winner !== null && fork.payload.winner !== frame.branch)
        return false;
    }
    if (run.payload.kind === "run" && run.payload.parent_token) {
      const parent = await this.ledger.get(
        "tokens",
        run.payload.parent_token,
        connection,
      );
      if (
        parent?.payload.kind !== "token" ||
        !(await this.live(parent.payload, connection))
      )
        return false;
    }
    return true;
  }
  async start(
    workflow: string,
    inputs: Json[],
    origin: Origin,
    digest = this.host.digest,
    id = identity("run", crypto.randomUUID()),
    parent: string | null = null,
    connection?: QueryConnection,
  ): Promise<string> {
    const plan = await this.host.plan(digest);
    const target = plan.workflows[workflow];
    if (!target) throw new Error("Workflow is not registered");
    if (inputs.length !== target.input_schemas.length)
      throw new Error("Workflow input arity mismatch");
    inputs.forEach((value, index) =>
      this.host.codec.value(target.input_schemas[index]!, value),
    );
    const work = async (db: QueryConnection) => {
      const parentEntry = parent
        ? await this.ledger.get("tokens", parent, db)
        : undefined;
      await this.lock(
        parentEntry?.payload.kind === "token" ? parentEntry.payload.run : id,
        db,
      );
      const run: Run = {
        kind: "run",
        workflow,
        inputs,
        origin,
        plan_digest: digest,
        parent_token: parent,
        outputs: null,
        error: null,
      };
      const inserted = await this.ledger.put("runs", id, run, "running", db);
      if (!inserted) {
        const prior = await this.ledger.get("runs", id, db);
        if (
          prior?.payload.kind !== "run" ||
          prior.payload.workflow !== workflow ||
          canonical(prior.payload.inputs) !== canonical(inputs)
        )
          throw new Error("Conflicting workflow identity");
        return;
      }
      await this.arrive(
        identity(id, "start"),
        {
          kind: "token",
          run: id,
          step: target.definition.start.step,
          frames: [],
          history: {},
        },
        db,
      );
    };
    if (connection) await work(connection);
    else await this.ledger.transaction(work);
    return id;
  }
  async edgeTargets(
    workflow: Workflow,
    run: Run,
    token: Token,
  ): Promise<string[]> {
    const targets: string[] = [];
    for (const edge of workflow.transitions.filter(
      (item) => item.from.step === token.step,
    )) {
      if (
        edge.when === null ||
        (await this.host.policies.guard(edge.when.$ref, {
          origin: run.origin,
          run: token.run,
          inputs: run.inputs,
          history: token.history,
        }))
      )
        targets.push(edge.to.step);
    }
    return targets;
  }
  async arrive(
    id: string,
    token: Token,
    connection: QueryConnection,
  ): Promise<void> {
    if (!(await this.ledger.put("tokens", id, token, "pending", connection)))
      return;
    const entry = await this.ledger.get("tokens", id, connection, true);
    if (entry?.payload.kind !== "token") throw new Error("Token missing");
    await this.activate({ ...entry, payload: entry.payload }, connection);
  }
  async activate(
    entry: Entry<Token>,
    connection: QueryConnection,
  ): Promise<void> {
    const token = entry.payload;
    const runEntry = await this.ledger.get("runs", token.run, connection, true);
    if (runEntry?.payload.kind !== "run") throw new Error("Run missing");
    const run = runEntry.payload;
    if (!(await this.live(token, connection))) {
      entry.status = "cancelled";
      await this.ledger.save("tokens", entry, connection);
      return;
    }
    const workflow = await this.definition(run);
    const step = workflow.steps[token.step];
    if (!step) throw new Error("Unknown workflow step");
    if (step.kind === "operation") {
      const op = await this.host.operation(
        run.plan_digest,
        step.operation.$ref,
      );
      const arguments_: Json[] = [];
      for (const binding of step.inputs)
        arguments_[binding.target] = this.value(binding.source, run, token);
      let input: Json;
      if (op.schema_input) {
        if (arguments_.length !== 1 || arguments_[0] === undefined)
          throw new Error("Schema operation step requires its complete input");
        input = arguments_[0];
      } else {
        const fields: { [key: string]: Json } = Object.create(null);
        for (let index = 0; index < arguments_.length; index++) {
          const name = op.input_names[index];
          if (name === undefined || arguments_[index] === undefined)
            throw new Error("Invalid operation input binding");
          fields[name] = arguments_[index]!;
        }
        input = fields;
      }
      this.host.codec.value(op.input_schema, input);
      const id = identity(entry.id, "operation");
      const job: Job = {
        kind: "job",
        target: op.id,
        input,
        input_hash: identity(
          op.id,
          canonical(input),
          canonical({
            principal: run.origin.principal,
            attributes: run.origin.attributes,
          }),
        ),
        plan_digest: run.plan_digest,
        origin: run.origin,
        token: entry.id,
        attempts: 0,
        result: null,
        error: null,
      };
      await this.ledger.put("jobs", id, job, "pending", connection);
      await this.ledger.put(
        "outbox",
        identity("command", id),
        { kind: "outbox", topic: "commands", message: id },
        "pending",
        connection,
      );
      entry.status = "waiting";
    } else if (step.kind === "workflow") {
      const inputs: Json[] = [];
      for (const binding of step.inputs)
        inputs[binding.target] = this.value(binding.source, run, token);
      entry.status = "waiting";
      await this.ledger.save("tokens", entry, connection);
      await this.start(
        step.workflow.$ref,
        inputs,
        run.origin,
        run.plan_digest,
        identity(entry.id, "nested"),
        entry.id,
        connection,
      );
      return;
    } else if (step.kind === "wait") {
      if (!step.correlation.length)
        throw new Error("Durable waits need typed correlation");
      const keys = step.correlation.map((item) => ({
        path: item.event_path,
        value: this.value(item.source, run, token),
      }));
      if (
        keys.some(
          (item) => item.value === null || typeof item.value === "object",
        )
      )
        throw new Error("Correlation must use non-null scalar values");
      const wait: Wait = {
        kind: "wait",
        run: token.run,
        token: entry.id,
        event: step.event.$ref,
        keys,
        timeout_at:
          step.timeout === null
            ? null
            : await this.ledger.after(step.timeout.seconds, connection),
        consumed: null,
      };
      await this.ledger.put("waits", entry.id, wait, "waiting", connection);
      entry.status = "waiting";
    } else if (step.kind === "fork") {
      const targets = await this.edgeTargets(workflow, run, token);
      if (!targets.length) throw new Error("Fork has no eligible branches");
      const join = workflow.steps[step.join.step];
      if (join?.kind !== "join")
        throw new Error("Fork lacks its declared join");
      const forkId = identity(entry.id, "fork");
      const fork: Fork = {
        kind: "fork",
        run: token.run,
        step: token.step,
        join: step.join.step,
        mode: join.mode,
        branches: targets,
        arrivals: {},
        winner: null,
        continuation: token,
      };
      await this.ledger.put("forks", forkId, fork, "waiting", connection);
      entry.status = "completed";
      await this.ledger.save("tokens", entry, connection);
      for (const branch of targets)
        await this.arrive(
          identity(forkId, branch),
          {
            ...token,
            step: branch,
            frames: [
              ...token.frames,
              { id: forkId, fork: token.step, join: step.join.step, branch },
            ],
          },
          connection,
        );
      return;
    } else {
      await this.join(entry, run, workflow, step, connection);
      return;
    }
    if (!(await this.ledger.save("tokens", entry, connection)))
      throw new Error("Token fence lost");
  }
  async advance(
    entry: Entry<Token>,
    connection: QueryConnection,
  ): Promise<void> {
    const token = entry.payload;
    const runEntry = await this.ledger.get("runs", token.run, connection, true);
    if (runEntry?.payload.kind !== "run") throw new Error("Run missing");
    if (!(await this.live(token, connection))) {
      entry.status = "cancelled";
      await this.ledger.save("tokens", entry, connection);
      return;
    }
    const run = runEntry.payload;
    const workflow = await this.definition(run);
    const edges = workflow.transitions.filter(
      (item) => item.from.step === token.step,
    );
    const targets = await this.edgeTargets(workflow, run, token);
    if (edges.length && targets.length !== 1)
      throw new Error(
        "Ordinary workflow transitions require exactly one eligible successor",
      );
    entry.status = "completed";
    if (!(await this.ledger.save("tokens", entry, connection)))
      throw new Error("Token fence lost");
    if (targets.length) {
      await this.arrive(
        identity(entry.id, targets[0]!),
        { ...token, step: targets[0]! },
        connection,
      );
      return;
    }
    if (token.frames.length)
      throw new Error("Branch terminated before its paired join");
    const outputs: Json[] = Array.from(
      { length: workflow.outputs.length },
      () => null,
    );
    for (const binding of workflow.output_bindings)
      outputs[binding.target.index] = this.value(binding.source, run, token);
    const schemas = (await this.host.plan(run.plan_digest)).workflows[
      run.workflow
    ]!.output_schemas;
    outputs.forEach((value, index) =>
      this.host.codec.value(schemas[index]!, value),
    );
    runEntry.payload = { ...run, outputs, error: null };
    runEntry.status = "completed";
    await this.ledger.save("runs", runEntry, connection);
    if (run.parent_token) {
      const parent = await this.ledger.get(
        "tokens",
        run.parent_token,
        connection,
        true,
      );
      if (parent?.payload.kind !== "token")
        throw new Error("Nested workflow parent missing");
      parent.payload = {
        ...parent.payload,
        history: { ...parent.payload.history, [parent.payload.step]: outputs },
      };
      await this.advance({ ...parent, payload: parent.payload }, connection);
    }
  }
  async join(
    entry: Entry<Token>,
    run: Run,
    workflow: Workflow,
    step: Extract<Step, { kind: "join" }>,
    connection: QueryConnection,
  ): Promise<void> {
    const frame = entry.payload.frames.at(-1);
    if (
      !frame ||
      frame.join !== entry.payload.step ||
      frame.fork !== step.fork.step
    )
      throw new Error("Join activation does not match fork frame");
    const forkEntry = await this.ledger.get(
      "forks",
      frame.id,
      connection,
      true,
    );
    if (forkEntry?.payload.kind !== "fork") throw new Error("Fork missing");
    const fork = forkEntry.payload;
    if (fork.winner !== null && fork.winner !== frame.branch) {
      entry.status = "cancelled";
      await this.ledger.save("tokens", entry, connection);
      return;
    }
    if (!fork.branches.includes(frame.branch))
      throw new Error("Inactive branch reached join");
    fork.arrivals[frame.branch] = entry.payload;
    entry.status = "completed";
    await this.ledger.save("tokens", entry, connection);
    const ready =
      fork.mode === "first-success" ||
      fork.branches.every((branch) => fork.arrivals[branch] !== undefined);
    if (!ready) {
      forkEntry.payload = fork;
      await this.ledger.save("forks", forkEntry, connection);
      return;
    }
    if (forkEntry.status === "completed") return;
    if (fork.mode === "first-success") fork.winner = frame.branch;
    forkEntry.payload = fork;
    forkEntry.status = "completed";
    await this.ledger.save("forks", forkEntry, connection);
    if (fork.mode === "first-success" && workflow.on_race_loss === "compensate")
      await this.recovery.begin(
        entry.payload.run,
        "race",
        connection,
        frame.id,
        frame.branch,
      );
    const history = { ...fork.continuation.history };
    for (const arrival of fork.mode === "first-success"
      ? [entry.payload]
      : Object.values(fork.arrivals))
      for (const [name, value] of Object.entries(arrival.history)) {
        if (
          fork.continuation.history[name] !== undefined &&
          canonical(fork.continuation.history[name]!) === canonical(value)
        )
          continue;
        if (
          history[name] !== undefined &&
          fork.continuation.history[name] !== undefined &&
          canonical(history[name]!) ===
            canonical(fork.continuation.history[name]!)
        ) {
          history[name] = value;
          continue;
        }
        if (
          history[name] !== undefined &&
          canonical(history[name]!) !== canonical(value)
        )
          throw new Error("Ambiguous parallel step output");
        history[name] = value;
      }
    const outputs: Json[] = Array.from(
      { length: step.outputs.length },
      () => null,
    );
    for (const binding of step.bindings) {
      if (fork.mode === "first-success" && binding.branch.step !== frame.branch)
        continue;
      const arrival = fork.arrivals[binding.branch.step];
      if (!arrival)
        throw new Error("Join output references an inactive branch");
      outputs[binding.target] = this.value(binding.source, run, arrival);
    }
    history[entry.payload.step] = outputs;
    const joined: Token = {
      ...fork.continuation,
      step: entry.payload.step,
      history,
    };
    const id = identity(frame.id, "joined");
    await this.ledger.put("tokens", id, joined, "pending", connection);
    const next = await this.ledger.get("tokens", id, connection, true);
    if (next?.payload.kind !== "token")
      throw new Error("Join continuation missing");
    await this.advance({ ...next, payload: next.payload }, connection);
  }
  async finish(
    job: Entry<Job>,
    result: Json,
    connection: QueryConnection,
  ): Promise<void> {
    if (await this.recovery.finish(job, connection)) return;
    if (job.payload.reconciling) {
      for (const recovery of await this.ledger.rows(
        connection,
        `SELECT * FROM ${this.ledger.table("recoveries")} WHERE ${this.ledger.scope()} AND status='parked' AND payload->>'pending_job'=$1`,
        [job.id],
      )) {
        recovery.status = "running";
        await this.ledger.save("recoveries", recovery, connection);
      }
      return;
    }
    if (!job.payload.token) return;
    const token = await this.ledger.get(
      "tokens",
      job.payload.token,
      connection,
      true,
    );
    if (token?.payload.kind !== "token") throw new Error("Job token missing");
    if (token.status === "completed" || token.status === "cancelled") return;
    token.payload = {
      ...token.payload,
      history: { ...token.payload.history, [token.payload.step]: [result] },
    };
    await this.advance({ ...token, payload: token.payload }, connection);
  }
  async intake(event: EventEnvelope): Promise<void> {
    const plan = await this.host.plan(event.plan_digest);
    const definition = plan.events[event.event];
    if (!definition) throw new ExecutionContractError("Unknown event");
    this.host.codec.value(definition.payload, event.payload);
    await this.ledger.transaction(async (connection) => {
      const priorIntake = await this.ledger.get(
        "inbox",
        event.id,
        connection,
        true,
      );
      const recovering = priorIntake?.payload.kind === "intake";
      if (priorIntake?.payload.kind === "intake") {
        if (priorIntake.status !== "pending") return;
        priorIntake.payload = event;
        priorIntake.status = "completed";
        await this.ledger.save("inbox", priorIntake, connection);
      }
      const inserted = recovering
        ? true
        : await this.ledger.put(
            "inbox",
            event.id,
            event,
            "completed",
            connection,
          );
      if (!inserted) {
        const prior = await this.ledger.get("inbox", event.id, connection);
        if (
          prior?.payload.kind !== "event" ||
          canonical({
            id: prior.payload.id,
            event: prior.payload.event,
            payload: prior.payload.payload,
            origin: {
              principal: prior.payload.origin.principal,
              attributes: prior.payload.origin.attributes,
            },
            plan_digest: prior.payload.plan_digest,
            causation: prior.payload.causation,
          }) !==
            canonical({
              id: event.id,
              event: event.event,
              payload: event.payload,
              origin: {
                principal: event.origin.principal,
                attributes: event.origin.attributes,
              },
              plan_digest: event.plan_digest,
              causation: event.causation,
            })
        )
          throw new ExecutionContractError(
            "Event ID reused with different content",
          );
        return;
      }
      for (const listener of definition.listeners) {
        const key = identity("listener", event.id, listener.target);
        if (listener.kind === "workflow") {
          const workflow = plan.workflows[listener.target];
          if (!workflow) throw new Error("Listener workflow unavailable");
          await this.start(
            listener.target,
            workflow.definition.inputs.length ? [event.payload] : [],
            event.origin,
            event.plan_digest,
            key,
            null,
            connection,
          );
        } else {
          const operation = plan.operations[listener.target];
          if (!operation) throw new Error("Listener operation unavailable");
          const input = operation.schema_input
            ? event.payload
            : operation.input_names.length
              ? { [operation.input_names[0]!]: event.payload }
              : {};
          this.host.codec.value(operation.input_schema, input);
          const job: Job = {
            kind: "job",
            target: listener.target,
            input,
            input_hash: identity(
              listener.target,
              canonical(input),
              canonical({
                principal: event.origin.principal,
                attributes: event.origin.attributes,
              }),
            ),
            plan_digest: event.plan_digest,
            origin: event.origin,
            token: null,
            attempts: 0,
            result: null,
            error: null,
          };
          await this.ledger.put("jobs", key, job, "pending", connection);
          await this.ledger.put(
            "outbox",
            identity("command", key),
            { kind: "outbox", topic: "commands", message: key },
            "pending",
            connection,
          );
        }
      }
    });
    await this.reconcile();
  }
  async reconcile(limit = 100): Promise<void> {
    const waits = await this.ledger.list("waits", ["waiting"], limit);
    for (const candidate of waits)
      await this.ledger.transaction(async (connection) => {
        if (candidate.payload.kind !== "wait") return;
        await this.lock(candidate.payload.run, connection);
        const waitEntry = await this.ledger.get(
          "waits",
          candidate.id,
          connection,
          true,
        );
        if (
          waitEntry?.payload.kind !== "wait" ||
          waitEntry.status !== "waiting"
        )
          return;
        const wait = waitEntry.payload;
        const token = await this.ledger.get(
          "tokens",
          wait.token,
          connection,
          true,
        );
        const run = await this.ledger.get("runs", wait.run, connection, true);
        if (token?.payload.kind !== "token" || run?.payload.kind !== "run")
          throw new Error("Wait execution missing");
        if (!(await this.live(token.payload, connection))) {
          waitEntry.status = "cancelled";
          await this.ledger.save("waits", waitEntry, connection);
          return;
        }
        const events = await this.ledger.rows(
          connection,
          `SELECT * FROM ${this.ledger.table("inbox")} WHERE ${this.ledger.scope()} AND status='completed' AND payload->>'kind'='event' AND target=$1 AND created>=$2::timestamptz AND ($3::timestamptz IS NULL OR created<=$3::timestamptz) ORDER BY created,id`,
          [wait.event, run.created, wait.timeout_at],
        );
        for (const event of events) {
          if (event.payload.kind !== "event") continue;
          const envelope = event.payload;
          let matches = false;
          try {
            matches = wait.keys.every(
              (key) =>
                canonical(path(envelope.payload, key.path)) ===
                canonical(key.value),
            );
          } catch {
            matches = false;
          }
          if (!matches) continue;
          const consumption = identity(
            "consumed",
            wait.run,
            token.payload.step,
            envelope.id,
          );
          if (await this.ledger.get("receipts", consumption, connection))
            continue;
          await this.ledger.put(
            "receipts",
            consumption,
            {
              kind: "receipt",
              input_hash: consumption,
              result: null,
              invalidates: [],
            },
            "completed",
            connection,
          );
          waitEntry.payload = { ...wait, consumed: envelope.id };
          waitEntry.status = "completed";
          await this.ledger.save("waits", waitEntry, connection);
          token.payload = {
            ...token.payload,
            history: {
              ...token.payload.history,
              [token.payload.step]: [envelope.payload],
            },
          };
          await this.advance({ ...token, payload: token.payload }, connection);
          return;
        }
        if (
          wait.timeout_at !== null &&
          Date.parse(wait.timeout_at) <=
            Date.parse(await this.ledger.after(0, connection))
        ) {
          waitEntry.status = "parked";
          token.status = "parked";
          run.status = "parked";
          run.payload = { ...run.payload, error: "wait_timeout" };
          await this.ledger.save("waits", waitEntry, connection);
          await this.ledger.save("tokens", token, connection);
          await this.ledger.save("runs", run, connection);
          if ((await this.definition(run.payload)).on_failure === "compensate")
            await this.recovery.begin(run.id, "failure", connection);
          else if (run.payload.parent_token)
            await this.park(run.payload.parent_token, connection);
        }
      });
    await this.recovery.reconcile(limit);
  }
  async retryRun(run: Entry<Run>, connection: QueryConnection): Promise<void> {
    const tokens = await this.ledger.rows(
      connection,
      `SELECT * FROM ${this.ledger.table("tokens")} WHERE ${this.ledger.scope()} AND scope=$1 AND status='parked' FOR UPDATE`,
      [run.id],
    );
    for (const token of tokens) {
      if (token.payload.kind !== "token") continue;
      const jobs = await this.ledger.rows(
        connection,
        `SELECT * FROM ${this.ledger.table("jobs")} WHERE ${this.ledger.scope()} AND scope=$1 AND status='parked' FOR UPDATE`,
        [token.id],
      );
      if (jobs.length) {
        for (const job of jobs) {
          if (job.payload.kind !== "job") continue;
          job.status = "pending";
          job.payload = { ...job.payload, attempts: 0, error: null };
          job.due = await this.ledger.after(0, connection);
          job.lease = null;
          job.lease_until = null;
          await this.ledger.save("jobs", job, connection);
          await this.ledger.put(
            "outbox",
            identity("retry", job.id, String(job.version)),
            { kind: "outbox", topic: "commands", message: job.id },
            "pending",
            connection,
          );
        }
        token.status = "waiting";
        await this.ledger.save("tokens", token, connection);
      } else {
        const nested = await this.ledger.get(
          "runs",
          identity(token.id, "nested"),
          connection,
          true,
        );
        if (nested?.payload.kind === "run" && nested.status === "parked") {
          const child = { ...nested, payload: nested.payload };
          await this.retryRun(child, connection);
          await this.ledger.save("runs", child, connection);
          token.status = "waiting";
          await this.ledger.save("tokens", token, connection);
          continue;
        }
        const wait = await this.ledger.get("waits", token.id, connection, true);
        if (wait?.payload.kind === "wait") {
          const definition = await this.definition(run.payload);
          const step = definition.steps[token.payload.step];
          if (step?.kind !== "wait") throw new Error("Invalid parked wait");
          wait.status = "waiting";
          wait.payload = {
            ...wait.payload,
            timeout_at:
              step.timeout === null
                ? null
                : await this.ledger.after(step.timeout.seconds, connection),
          };
          await this.ledger.save("waits", wait, connection);
          token.status = "waiting";
          await this.ledger.save("tokens", token, connection);
        }
      }
    }
    run.status = "running";
    run.payload = { ...run.payload, error: null };
  }
}
