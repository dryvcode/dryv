import { valuePortState } from "#/foundation/ref";
import type {
  DeclarationRef,
  StepInputBindingState,
  WorkflowStepRefState,
  WorkflowStepState,
} from "#/contracts/index";
import type { DurationInput } from "#/behavior/duration";
import { seconds } from "#/behavior/duration";
import type {
  EventRef,
  InferValueRef,
  OperationInputSpec,
  OperationRef,
  PropertyRef,
  SchemaRef,
  TupleIndex,
  ValueRef,
  ValueRefTuple,
  WorkflowRef,
} from "#/foundation/ref";

// Workflow steps bind operation inputs by position. A schema input is position 0. Named
// fields follow declaration order, which object types can't express, so they're loose.
type LoosePort = PropertyRef;
type LoosePorts = readonly [
  LoosePort,
  LoosePort,
  LoosePort,
  LoosePort,
  LoosePort,
  LoosePort,
  LoosePort,
  LoosePort,
];
type StepInputs<T> = T extends SchemaRef
  ? readonly [T]
  : T extends OperationInputSpec
    ? LoosePorts
    : readonly [];
type StepOutputs<T> = T extends ValueRef ? readonly [T] : readonly [];
import { WorkflowValueSource } from "#/orchestration/value-source";

interface WorkflowOwner {
  ref(): DeclarationRef<"workflow">;
}

export abstract class WorkflowStepDeclaration {
  private _workflow?: WorkflowOwner;
  private _name?: string;

  attach(workflow: WorkflowOwner, name: string): void {
    if (this._workflow !== undefined) {
      throw new TypeError("workflow step is already attached");
    }
    this._workflow = workflow;
    this._name = name;
  }

  refState(): WorkflowStepRefState {
    if (this._workflow === undefined || this._name === undefined) {
      throw new TypeError(
        "workflow step must be attached before it can be referenced",
      );
    }
    return { workflow: this._workflow.ref(), step: this._name };
  }

  abstract toState(): WorkflowStepState;
}

export class CompensationDeclaration {
  private bindings: { target: number; source: WorkflowValueSource }[] = [];
  constructor(private readonly operation: OperationRef) {}
  input(index: number, source: WorkflowValueSource): this {
    if (!Number.isInteger(index) || index < 0)
      throw new TypeError("Invalid compensation input index");
    this.bindings.push({ target: index, source });
    return this;
  }
  toState(): import("#/contracts/index").StepCompensationState {
    return {
      operation: this.operation.ref(),
      inputs: this.bindings.map((item) => ({
        target: item.target,
        source: item.source.toState(),
      })),
    };
  }
}

abstract class InvokingWorkflowStepDeclaration<
  TInputs extends ValueRefTuple,
  TOutputs extends ValueRefTuple,
> extends WorkflowStepDeclaration {
  protected compensation?: CompensationDeclaration;
  compensate(operation: OperationRef): CompensationDeclaration {
    if (this.compensation) throw new TypeError("Compensation already declared");
    this.compensation = new CompensationDeclaration(operation);
    return this.compensation;
  }
  private _inputs: {
    readonly target: number;
    readonly source: WorkflowValueSource<unknown>;
  }[] = [];

  input<I extends TupleIndex<TInputs>>(
    index: I,
    source: WorkflowValueSource<InferValueRef<TInputs[I]>>,
  ): this {
    this._inputs.push({ target: index, source });
    return this;
  }

  output<I extends TupleIndex<TOutputs>>(
    index: I,
  ): WorkflowValueSource<InferValueRef<TOutputs[I]>> {
    return new WorkflowValueSource(() => ({
      kind: "step-output",
      step: this.refState(),
      index,
    }));
  }

  protected inputStates(): readonly StepInputBindingState[] {
    return this._inputs.map(({ target, source }) => ({
      target,
      source: source.toState(),
    }));
  }
}

/** Workflow steps still bind operation inputs by position: named fields in order, or the
 * schema input as position 0; the output is position 0. */
export class OperationStepDeclaration<
  TInputs extends ValueRefTuple = ValueRefTuple,
  TOutputs extends ValueRefTuple = ValueRefTuple,
> extends InvokingWorkflowStepDeclaration<TInputs, TOutputs> {
  readonly #operation: OperationRef;

  constructor(operation: OperationRef) {
    super();
    this.#operation = operation;
  }

  toState(): WorkflowStepState {
    return {
      kind: "operation",
      operation: this.#operation.ref(),
      inputs: this.inputStates(),
      ...(this.compensation
        ? { compensation: this.compensation.toState() }
        : {}),
    };
  }
}

export class NestedWorkflowStepDeclaration<
  TInputs extends ValueRefTuple,
  TOutputs extends ValueRefTuple,
> extends InvokingWorkflowStepDeclaration<TInputs, TOutputs> {
  readonly #workflow: WorkflowRef<unknown, TInputs, TOutputs>;

  constructor(workflow: WorkflowRef<unknown, TInputs, TOutputs>) {
    super();
    this.#workflow = workflow;
  }

  toState(): WorkflowStepState {
    return {
      kind: "workflow",
      workflow: this.#workflow.ref(),
      inputs: this.inputStates(),
      ...(this.compensation
        ? { compensation: this.compensation.toState() }
        : {}),
    };
  }
}

export class WaitStepDeclaration<
  TPayload = never,
> extends WorkflowStepDeclaration {
  private readonly correlations: {
    eventPath: readonly string[];
    source: WorkflowValueSource;
  }[] = [];
  readonly #event: EventRef<TPayload>;
  readonly #timeout: DurationInput | undefined;

  constructor(event: EventRef<TPayload>, timeout?: DurationInput) {
    super();
    this.#event = event;
    this.#timeout = timeout;
  }

  correlate(eventPath: readonly string[], source: WorkflowValueSource): this {
    this.correlations.push({ eventPath: [...eventPath], source });
    return this;
  }
  payload(): [TPayload] extends [never]
    ? never
    : WorkflowValueSource<TPayload> {
    return new WorkflowValueSource(() => ({
      kind: "event-payload",
      step: this.refState(),
    })) as [TPayload] extends [never] ? never : WorkflowValueSource<TPayload>;
  }

  toState(): WorkflowStepState {
    return {
      kind: "wait",
      correlation: this.correlations.map((item) => ({
        eventPath: item.eventPath,
        source: item.source.toState(),
      })),
      event: this.#event.ref(),
      ...(this.#timeout === undefined
        ? {}
        : {
            timeout:
              typeof this.#timeout === "number"
                ? seconds(this.#timeout)
                : this.#timeout,
          }),
    };
  }
}

export function operationStep<
  TInput extends OperationInputSpec | undefined,
  TOutput extends ValueRef | undefined,
>(
  operation: OperationRef<TInput, TOutput>,
): OperationStepDeclaration<
  StepInputs<TInput> & ValueRefTuple,
  StepOutputs<TOutput> & ValueRefTuple
> {
  return new OperationStepDeclaration(operation as unknown as OperationRef);
}

export function workflowStep<
  TSteps,
  TInputs extends ValueRefTuple,
  TOutputs extends ValueRefTuple,
>(
  workflow: WorkflowRef<TSteps, TInputs, TOutputs>,
): NestedWorkflowStepDeclaration<TInputs, TOutputs> {
  return new NestedWorkflowStepDeclaration(workflow);
}

export function waitFor<TPayload>(
  value: EventRef<TPayload>,
  timeout?: DurationInput,
): WaitStepDeclaration<TPayload> {
  return new WaitStepDeclaration(value, timeout);
}

export class ForkStepDeclaration extends WorkflowStepDeclaration {
  constructor(private readonly join: string) {
    super();
  }
  toState(): WorkflowStepState {
    return { kind: "fork", join: { ...this.refState(), step: this.join } };
  }
}
export class JoinStepDeclaration<
  TOutputs extends ValueRefTuple = readonly [],
> extends WorkflowStepDeclaration {
  private ports: ValueRefTuple = [];
  private bindings: {
    branch: string;
    target: number;
    source: WorkflowValueSource;
  }[] = [];
  constructor(
    private readonly fork: string,
    private readonly mode: "all" | "first-success",
  ) {
    super();
  }
  outputs<const T extends ValueRefTuple>(...ports: T): JoinStepDeclaration<T> {
    this.ports = [...ports];
    return this as unknown as JoinStepDeclaration<T>;
  }
  bindOutput(
    branch: string,
    target: number,
    source: WorkflowValueSource,
  ): this {
    this.bindings.push({ branch, target, source });
    return this;
  }
  output<I extends TupleIndex<TOutputs>>(
    index: I,
  ): WorkflowValueSource<InferValueRef<TOutputs[I]>> {
    return new WorkflowValueSource(() => ({
      kind: "step-output",
      step: this.refState(),
      index,
    }));
  }
  toState(): WorkflowStepState {
    return {
      kind: "join",
      fork: { ...this.refState(), step: this.fork },
      mode: this.mode,
      outputs: this.ports.map(valuePortState),
      bindings: this.bindings.map((item) => ({
        branch: { ...this.refState(), step: item.branch },
        target: item.target,
        source: item.source.toState(),
      })),
    };
  }
}
export const forkStep = (join: string) => new ForkStepDeclaration(join);
export const joinStep = (fork: string, mode: "all" | "first-success") =>
  new JoinStepDeclaration(fork, mode);
