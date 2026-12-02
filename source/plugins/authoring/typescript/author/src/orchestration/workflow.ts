import {
  explanation,
  normalizeTags,
  optionalSemanticMetadata,
} from "#/foundation/metadata";
import type {
  ExplanationKindState,
  ExplanationState,
  WorkflowRoleState,
} from "#/contracts/index";
import type {
  WorkflowOutputBindingState,
  WorkflowState,
  WorkflowStepRefState,
  WorkflowStepState,
  WorkflowTransitionState,
} from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import { valuePortState } from "#/foundation/ref";
import type {
  InferValueRef,
  PolicyRef,
  TupleIndex,
  ValueRefTuple,
} from "#/foundation/ref";
import {
  optionalDescription,
  optionalOwner,
  optionalOrigin,
  requirePresent,
  requireText,
} from "#/foundation/metadata";
import type { WorkflowStepDeclaration } from "#/orchestration/steps";
import { WorkflowValueSource } from "#/orchestration/value-source";

export type WorkflowStepMap = Readonly<Record<string, WorkflowStepDeclaration>>;

export class WorkflowDeclaration<
  TSteps extends WorkflowStepMap = Record<string, never>,
  TInputs extends ValueRefTuple = readonly [],
  TOutputs extends ValueRefTuple = readonly [],
> extends Declaration<"workflow"> {
  declare readonly __steps?: TSteps;
  declare readonly __inputs?: TInputs;
  declare readonly __outputs?: TOutputs;
  private _onFailure?: "park" | "compensate";
  private _onCancel?: "cancel" | "compensate";
  private _onRaceLoss?: "retain" | "compensate";
  onFailure(value: "park" | "compensate"): this {
    this._onFailure = value;
    return this;
  }
  onCancel(value: "cancel" | "compensate"): this {
    this._onCancel = value;
    return this;
  }
  onRaceLoss(value: "retain" | "compensate"): this {
    this._onRaceLoss = value;
    return this;
  }
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];
  private _role?: WorkflowRoleState;
  private _inputs: ValueRefTuple = [];
  private _outputs: ValueRefTuple = [];
  private _outputBindings: {
    readonly target: number;
    readonly source: WorkflowValueSource<unknown>;
  }[] = [];
  private _steps: WorkflowStepMap = {};
  private _start?: string;
  private _transitions: WorkflowTransitionState[] = [];

  constructor() {
    super("workflow");
  }

  description(value: string): this {
    this._description = requireText(value, "workflow description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "explanation"));
    return this;
  }

  role(value: WorkflowRoleState): this {
    this._role = value;
    return this;
  }

  inputs<const T extends ValueRefTuple>(
    ...values: T
  ): WorkflowDeclaration<TSteps, T, TOutputs> {
    this._inputs = [...values];
    return this as unknown as WorkflowDeclaration<TSteps, T, TOutputs>;
  }

  outputs<const T extends ValueRefTuple>(
    ...values: T
  ): WorkflowDeclaration<TSteps, TInputs, T> {
    this._outputs = [...values];
    return this as unknown as WorkflowDeclaration<TSteps, TInputs, T>;
  }

  input<I extends TupleIndex<TInputs>>(
    index: I,
  ): WorkflowValueSource<InferValueRef<TInputs[I]>> {
    return new WorkflowValueSource(() => ({
      kind: "workflow-input",
      port: {
        workflow: this.ref(),
        direction: "input",
        index,
      },
    }));
  }

  bindOutput<I extends TupleIndex<TOutputs>>(
    index: I,
    source: WorkflowValueSource<InferValueRef<TOutputs[I]>>,
  ): this {
    this._outputBindings.push({ target: index, source });
    return this;
  }

  steps<const T extends WorkflowStepMap>(
    values: T,
  ): WorkflowDeclaration<T, TInputs, TOutputs> {
    for (const [name, step] of Object.entries(values)) {
      step.attach(this, requireText(name, "workflow step name"));
    }
    this._steps = { ...values };
    return this as unknown as WorkflowDeclaration<T, TInputs, TOutputs>;
  }

  start<K extends Extract<keyof TSteps, string>>(value: K): this {
    this._start = value;
    return this;
  }

  transition<
    F extends Extract<keyof TSteps, string>,
    T extends Extract<keyof TSteps, string>,
  >(from: F, to: T, when?: PolicyRef): this {
    this._transitions.push({
      from: this.stepRef(from),
      to: this.stepRef(to),
      ...(when === undefined ? {} : { when: when.ref() }),
    });
    return this;
  }

  private stepRef(step: string): WorkflowStepRefState {
    return { workflow: this.ref(), step };
  }

  override toState(): WorkflowState {
    if (this._start === undefined) {
      throw new TypeError("Workflow requires .start(...)");
    }
    const stepsState: Record<string, WorkflowStepState> = {};
    for (const key of Object.keys(this._steps).sort()) {
      stepsState[key] = requirePresent(
        this._steps[key],
        `workflow step ${key}`,
      ).toState();
    }
    const outputBindings: WorkflowOutputBindingState[] =
      this._outputBindings.map(({ target, source }) => ({
        target: {
          workflow: this.ref(),
          direction: "output",
          index: target,
        },
        source: source.toState(),
      }));
    return {
      identity: this.identity,
      ...(this._onFailure ? { onFailure: this._onFailure } : {}),
      ...(this._onCancel ? { onCancel: this._onCancel } : {}),
      ...(this._onRaceLoss ? { onRaceLoss: this._onRaceLoss } : {}),
      kind: "workflow",
      ...optionalSemanticMetadata(this._tags, this._explanations),
      ...(this._role === undefined ? {} : { role: this._role }),
      inputs: this._inputs.map(valuePortState),
      outputs: this._outputs.map(valuePortState),
      outputBindings,
      start: this.stepRef(this._start),
      steps: stepsState,
      transitions: this._transitions.map((item) => ({ ...item })),
      ...optionalDescription(this._description),
      ...optionalOwner(this._group, this._feature),
      ...optionalOrigin(this._origin),
    };
  }
}

export function workflow(): WorkflowDeclaration {
  return new WorkflowDeclaration();
}
