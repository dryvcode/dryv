import type {
  Json,
  Row,
  Plan,
  TrustedContext,
} from "#dryv-persistence/persistence.types";
export type {
  Json,
  Row,
  Plan,
  TrustedContext,
  QueryConnection,
  TransactionConnection,
} from "#dryv-persistence/persistence.types";
export interface Ref {
  $ref: string;
}
export interface StepRef extends Ref {
  step: string;
}
export interface PortRef extends Ref {
  index: number;
  direction: "input" | "output";
}
export interface Port {
  name: string | null;
  value: Ref;
}
export interface ValueSource {
  kind: "input" | "output" | "policy" | "literal" | "object";
  path: string[];
  policy: Ref | null;
  name: string | null;
  value: Json;
  fields: { [key: string]: ValueSource };
}
export type WorkflowSource =
  | { kind: "workflow-input"; port: PortRef; path: string[] }
  | { kind: "step-output"; step: StepRef; index: number; path: string[] }
  | { kind: "event-payload"; step: StepRef; path: string[] };
export interface InputBinding {
  target: number;
  source: WorkflowSource;
}
export interface StepCompensation {
  operation: Ref;
  inputs: InputBinding[];
}
export type Step =
  | {
      kind: "operation";
      operation: Ref;
      inputs: InputBinding[];
      compensation?: StepCompensation | null;
    }
  | {
      kind: "workflow";
      workflow: Ref;
      inputs: InputBinding[];
      compensation?: StepCompensation | null;
    }
  | {
      kind: "wait";
      event: Ref;
      timeout: { seconds: number } | null;
      correlation: { event_path: string[]; source: WorkflowSource }[];
    }
  | { kind: "fork"; join: StepRef }
  | {
      kind: "join";
      fork: StepRef;
      mode: "all" | "first-success";
      outputs: Port[];
      bindings: { branch: StepRef; target: number; source: WorkflowSource }[];
    };
export interface Workflow {
  on_failure?: "park" | "compensate";
  on_cancel?: "cancel" | "compensate";
  on_race_loss?: "retain" | "compensate";
  inputs: Port[];
  outputs: Port[];
  start: StepRef;
  steps: { [key: string]: Step };
  transitions: { from: StepRef; to: StepRef; when: Ref | null }[];
  output_bindings: { target: PortRef; source: WorkflowSource }[];
}
export type ValueSchema = { [key: string]: Json };
export interface OperationPlan {
  id: string;
  persistence: Plan | null;
  input_names: string[];
  schema_input: boolean;
  input_schema: ValueSchema;
  output_schema: ValueSchema;
  emissions: { event: Ref; payload: ValueSource }[];
  max_attempts: number;
  backoff: number;
  idempotency: string | null;
  timeout: number | null;
  external: boolean;
  authenticated: boolean;
  policies: string[];
  emitted_events: string[];
}
export interface EventPlan {
  id: string;
  payload: ValueSchema;
  listeners: { kind: "operation" | "workflow"; target: string }[];
}
export interface ExecutionPlan {
  application: string;
  coordinator: string;
  stores: { name: string; namespace: string }[];
  operations: { [key: string]: OperationPlan };
  events: { [key: string]: EventPlan };
  workflows: {
    [key: string]: {
      definition: Workflow;
      input_schemas: ValueSchema[];
      output_schemas: ValueSchema[];
    };
  };
}
export interface Origin {
  principal: string | null;
  attributes: Row;
}
export interface EventEnvelope {
  kind: "event";
  id: string;
  event: string;
  payload: Json;
  origin: Origin;
  plan_digest: string;
  causation: string | null;
}
export interface PlanRecord {
  kind: "plan";
  digest: string;
  document: string;
}
export interface Receipt {
  kind: "receipt";
  input_hash: string;
  result: Json;
  invalidates: string[];
}
export interface Job {
  recovery?: string | null;
  undo_token?: string | null;
  reconciling?: boolean;
  kind: "job";
  target: string;
  input: Json;
  input_hash: string;
  plan_digest: string;
  origin: Origin;
  token: string | null;
  attempts: number;
  result: Json;
  error: string | null;
}
export interface Frame {
  id: string;
  fork: string;
  join: string;
  branch: string;
}
export interface Token {
  compensated?: boolean;
  compensation_recovery?: string | null;
  kind: "token";
  run: string;
  step: string;
  frames: Frame[];
  history: { [step: string]: Json[] };
}
export interface Run {
  kind: "run";
  workflow: string;
  inputs: Json[];
  plan_digest: string;
  origin: Origin;
  parent_token: string | null;
  outputs: Json[] | null;
  error: string | null;
}
export interface Fork {
  kind: "fork";
  run: string;
  step: string;
  join: string;
  mode: "all" | "first-success";
  branches: string[];
  arrivals: { [branch: string]: Token };
  winner: string | null;
  continuation: Token;
}
export interface Wait {
  kind: "wait";
  run: string;
  token: string;
  event: string;
  keys: { path: string[]; value: Json }[];
  timeout_at: string | null;
  consumed: string | null;
}
export interface Outbox {
  kind: "outbox";
  topic: "events" | "commands";
  message: EventEnvelope | string;
}
export interface Action {
  kind: "action";
  actor: string;
  reason: string;
  action: "retry" | "cancel";
  target: string;
}
export interface Intake {
  kind: "intake";
  envelope: EventEnvelope;
  error: string;
}
export interface Poison {
  kind: "poison";
  message: string;
  error: string;
}
export interface Recovery {
  kind: "recovery";
  run: string;
  trigger: "failure" | "cancel" | "race";
  fork: string | null;
  winner: string | null;
  done: string[];
  uncompensated: string[];
  pending_job: string | null;
  error: string | null;
}
export type Document =
  | Recovery
  | Intake
  | Poison
  | PlanRecord
  | Receipt
  | Job
  | Token
  | Run
  | Fork
  | Wait
  | Outbox
  | Action
  | EventEnvelope;
export type Table =
  | "plans"
  | "outbox"
  | "receipts"
  | "inbox"
  | "jobs"
  | "runs"
  | "tokens"
  | "forks"
  | "waits"
  | "actions"
  | "recoveries";
export type Status =
  | "pending"
  | "running"
  | "waiting"
  | "completed"
  | "parked"
  | "cancelled"
  | "compensating"
  | "compensated"
  | "partially-compensated";
export interface Entry<T extends Document = Document> {
  id: string;
  payload: T;
  status: Status;
  version: number;
  due: string;
  lease: string | null;
  lease_until: string | null;
  created: string;
  updated: string;
}
export interface PolicyAdapter {
  capture(context: TrustedContext): Promise<Origin>;
  restore(origin: Origin, operation: string): Promise<TrustedContext>;
  guard(
    policy: string,
    context: {
      origin: Origin;
      run: string;
      inputs: Json[];
      history: { [step: string]: Json[] };
    },
  ): Promise<boolean>;
  authorizeAction(action: "retry" | "cancel", target: string): Promise<string>;
}
export interface ExternalHandler {
  idempotent: true;
  execute(
    input: Json,
    context: TrustedContext,
    key: string,
    signal: AbortSignal,
  ): Promise<Json>;
}
export interface RedisCommands {
  command(args: string[]): Promise<unknown>;
}
export interface WorkerOptions {
  prefix: string;
  group: string;
  consumer: string;
  leaseSeconds: number;
  heartbeatSeconds: number;
  receiptSeconds: number;
  batchSize: number;
  pollMilliseconds: number;
}

/** Native participants own their transaction/session, receipts and committed transport copies. */
export interface ParticipantReceipt {
  input_hash: string;
  result: Json;
  invalidates: string[];
}
export interface DurableParticipant {
  retryable(error: unknown): boolean;
  receipt(key: string): Promise<ParticipantReceipt | null>;
  execute(
    operation: OperationPlan,
    key: string,
    input: Json,
    origin: Origin,
    context: TrustedContext,
    events: (
      effects: import("#dryv-persistence/persistence.types").OperationEffect[],
    ) => Promise<EventEnvelope[]>,
  ): Promise<Json>;
  relay(
    publish: (event: EventEnvelope) => Promise<void>,
    limit: number,
  ): Promise<void>;
}
