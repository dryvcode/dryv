import type {
  FieldSourceInputState,
  FieldSourcePurposeState,
  FieldSourceState,
} from "#/contracts/index";
import type { InputFieldName } from "#/behavior/operation";
import type {
  OperationInputSpec,
  OperationRef,
  SchemaFieldRef,
  ValueRef,
} from "#/foundation/ref";
import { OperationPortRef } from "#/foundation/ref";

type AnyInput = OperationInputSpec | undefined;
type AnyOutput = ValueRef | undefined;

export class SourceInputValue {
  toState(): FieldSourceInputState {
    return { kind: "value" };
  }
}

export class SourceInputField {
  readonly #resolve: () => SchemaFieldRef<unknown>;

  constructor(resolve: () => SchemaFieldRef<unknown>) {
    this.#resolve = resolve;
  }

  toState(): FieldSourceInputState {
    return { kind: "field", value: this.#resolve().toState() };
  }
}

export type SourceInput = SourceInputValue | SourceInputField;

export class FieldSourceDeclaration<
  TInput extends AnyInput = AnyInput,
  TOutput extends AnyOutput = AnyOutput,
> {
  readonly #purpose: FieldSourcePurposeState;
  readonly #operation: OperationRef<TInput, TOutput>;
  private _output?: OperationPortRef<unknown, "output">;
  private _inputs: {
    readonly target: OperationPortRef<unknown, "input">;
    readonly source: SourceInput;
  }[] = [];

  constructor(
    purpose: FieldSourcePurposeState,
    operation: OperationRef<TInput, TOutput>,
  ) {
    this.#purpose = purpose;
    this.#operation = operation;
  }

  /** The source operation's output supplies the value. */
  output(): this {
    this._output = new OperationPortRef(this.#operation.ref(), "output");
    return this;
  }

  /** Supply one named input field of the source operation. */
  input(field: InputFieldName<TInput>, sourceInput: SourceInput): this {
    this._inputs.push({
      target: new OperationPortRef(this.#operation.ref(), "input", field),
      source: sourceInput,
    });
    return this;
  }

  toState(): FieldSourceState {
    if (this._output === undefined) {
      throw new TypeError("field source requires .output()");
    }
    return {
      purpose: this.#purpose,
      output: this._output.toState(),
      ...(this._inputs.length === 0
        ? {}
        : {
            inputs: this._inputs.map(({ target, source }) => ({
              target: target.toState(),
              source: source.toState(),
            })),
          }),
    };
  }
}

function operationSource<TInput extends AnyInput, TOutput extends AnyOutput>(
  purpose: FieldSourcePurposeState,
  operation: OperationRef<TInput, TOutput>,
): FieldSourceDeclaration<TInput, TOutput> {
  return new FieldSourceDeclaration(purpose, operation);
}

function sourceValue<TInput extends AnyInput, TOutput extends AnyOutput>(
  operation: OperationRef<TInput, TOutput>,
): FieldSourceDeclaration<TInput, TOutput>;
function sourceValue(): SourceInputValue;
function sourceValue<TInput extends AnyInput, TOutput extends AnyOutput>(
  operation?: OperationRef<TInput, TOutput>,
): FieldSourceDeclaration<TInput, TOutput> | SourceInputValue {
  return operation === undefined
    ? new SourceInputValue()
    : operationSource("value", operation);
}

export const source = Object.freeze({
  value: sourceValue,
  resolve<TInput extends AnyInput, TOutput extends AnyOutput>(
    operation: OperationRef<TInput, TOutput>,
  ): FieldSourceDeclaration<TInput, TOutput> {
    return operationSource("resolve", operation);
  },
  options<TInput extends AnyInput, TOutput extends AnyOutput>(
    operation: OperationRef<TInput, TOutput>,
  ): FieldSourceDeclaration<TInput, TOutput> {
    return operationSource("options", operation);
  },
  field(resolve: () => SchemaFieldRef<unknown>): SourceInputField {
    return new SourceInputField(resolve);
  },
});
