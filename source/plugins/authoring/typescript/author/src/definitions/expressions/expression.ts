import type {
  ArithmeticOperatorState,
  ExplanationKindState,
  ExplanationState,
  CanonicalValue,
  ComparisonOperatorState,
  ExpressionState,
  ExpressionValueState,
  LogicalOperatorState,
  TemporalDurationState,
} from "#/contracts/index";
import { Declaration } from "#/foundation/declaration";
import {
  explanation,
  normalizeTags,
  optionalDescription,
  optionalOrigin,
  optionalOwner,
  optionalSemanticMetadata,
  requireText,
} from "#/foundation/metadata";
import type { ExpressionRef } from "#/foundation/ref";

export type ExpressionInput<T = unknown> =
  | ExpressionDeclaration<T>
  | ExpressionRef<T>;

type AtLeastTwo<T> = [T, T, ...T[]];

function cloneCanonical(value: CanonicalValue): CanonicalValue {
  return structuredClone(value);
}

function cloneExpression(value: ExpressionValueState): ExpressionValueState {
  if ("identity" in value) return value;
  if ("context" in value) {
    return { context: value.context, path: [...value.path] };
  }
  if ("duration" in value) return { duration: { ...value.duration } };
  if ("operator" in value) {
    if ("values" in value) {
      return {
        operator: value.operator,
        values: value.values.map(cloneExpression),
      };
    }
    if (value.operator === "not") {
      return { operator: "not", value: cloneExpression(value.value) };
    }
    return {
      operator: value.operator,
      left: cloneExpression(value.left),
      right: cloneExpression(value.right),
    };
  }
  if ("function" in value) {
    if ("field" in value) return { ...value };
    if (value.function === "now") return { function: "now" };
    if (value.function === "in-time-zone") {
      return {
        function: "in-time-zone",
        value: cloneExpression(value.value),
        timeZone: value.timeZone,
      };
    }
    return { function: value.function, value: cloneExpression(value.value) };
  }
  return { value: cloneCanonical(value.value) };
}

function inline(value: ExpressionInput): ExpressionValueState {
  return value instanceof ExpressionDeclaration
    ? value.expressionValueState()
    : value.ref();
}

function variadic<T>(
  operator: ArithmeticOperatorState | LogicalOperatorState,
  values: readonly ExpressionInput[],
): ExpressionDeclaration<T> {
  if (values.length < 2) {
    throw new TypeError(`${operator} expression requires at least two values`);
  }
  return new ExpressionDeclaration<T>({
    operator,
    values: values.map(inline),
  });
}

function comparison(
  operator: ComparisonOperatorState,
  left: ExpressionInput,
  right: ExpressionInput,
): ExpressionDeclaration<boolean> {
  return new ExpressionDeclaration<boolean>({
    operator,
    left: inline(left),
    right: inline(right),
  });
}

function temporalFunction(
  functionName: "date" | "time" | "date-time" | "instant" | "year-month",
  input: ExpressionInput,
): ExpressionDeclaration<string> {
  return new ExpressionDeclaration<string>({
    function: functionName,
    value: inline(input),
  });
}

export class ExpressionDeclaration<
  T = unknown,
> extends Declaration<"expression"> {
  declare readonly __value?: T;
  readonly #value: ExpressionValueState;
  private _description?: string;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  constructor(value: ExpressionValueState) {
    super("expression");
    this.#value = cloneExpression(value);
  }

  description(value: string): this {
    this._description = requireText(value, "expression description");
    return this;
  }

  tags(...values: readonly string[]): this {
    this._tags = [...normalizeTags(values, "expression tags")];
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push(explanation(kind, text, "expression explanation"));
    return this;
  }

  /** @internal Used only when composing one expression definition from another. */
  expressionValueState(): ExpressionValueState {
    return cloneExpression(this.#value);
  }

  override toState(): ExpressionState {
    return {
      identity: this.identity,
      kind: "expression",
      ...optionalOwner(this._group, this._feature),
      ...optionalDescription(this._description),
      ...optionalSemanticMetadata(this._tags, this._explanations),
      value: this.expressionValueState(),
      ...optionalOrigin(this._origin),
    };
  }
}

export function value<const T extends CanonicalValue>(
  input: T,
): ExpressionDeclaration<T> {
  return new ExpressionDeclaration<T>({ value: cloneCanonical(input) });
}

export function context<T = unknown>(
  name: string,
  ...path: readonly string[]
): ExpressionDeclaration<T> {
  const contextName = requireText(name, "expression context");
  for (const segment of path) {
    requireText(segment, "expression context path segment");
  }
  return new ExpressionDeclaration<T>({
    context: contextName,
    path: [...path],
  });
}

export function duration(
  input: TemporalDurationState,
): ExpressionDeclaration<TemporalDurationState> {
  const units = [
    "years",
    "months",
    "days",
    "hours",
    "minutes",
    "seconds",
    "milliseconds",
  ] as const;
  let positive = false;
  for (const unit of units) {
    const amount = input[unit];
    if (amount === undefined) continue;
    if (!Number.isInteger(amount) || amount < 0) {
      throw new TypeError(
        `expression duration ${unit} must be a non-negative integer`,
      );
    }
    if (amount > 0) positive = true;
  }
  if (!positive) {
    throw new TypeError(
      "expression duration requires at least one positive unit",
    );
  }
  return new ExpressionDeclaration<TemporalDurationState>({
    duration: { ...input },
  });
}

export const expression = Object.freeze({
  equal: (left: ExpressionInput, right: ExpressionInput) =>
    comparison("equal", left, right),
  notEqual: (left: ExpressionInput, right: ExpressionInput) =>
    comparison("not-equal", left, right),
  lessThan: (left: ExpressionInput, right: ExpressionInput) =>
    comparison("less-than", left, right),
  lessThanOrEqual: (left: ExpressionInput, right: ExpressionInput) =>
    comparison("less-than-or-equal", left, right),
  greaterThan: (left: ExpressionInput, right: ExpressionInput) =>
    comparison("greater-than", left, right),
  greaterThanOrEqual: (left: ExpressionInput, right: ExpressionInput) =>
    comparison("greater-than-or-equal", left, right),
  add: (...values: AtLeastTwo<ExpressionInput>) =>
    variadic<number>("add", values),
  subtract: (...values: AtLeastTwo<ExpressionInput>) =>
    variadic<number>("subtract", values),
  multiply: (...values: AtLeastTwo<ExpressionInput>) =>
    variadic<number>("multiply", values),
  divide: (...values: AtLeastTwo<ExpressionInput>) =>
    variadic<number>("divide", values),
  and: (...values: AtLeastTwo<ExpressionInput>) =>
    variadic<boolean>("and", values),
  or: (...values: AtLeastTwo<ExpressionInput>) =>
    variadic<boolean>("or", values),
  not: (input: ExpressionInput) =>
    new ExpressionDeclaration<boolean>({
      operator: "not",
      value: inline(input),
    }),
  spatial: {
    envelope: (field: string) =>
      new ExpressionDeclaration({
        function: "envelope",
        field: requireText(field, "geometry field"),
      }),
    centroid: (field: string) =>
      new ExpressionDeclaration({
        function: "centroid",
        field: requireText(field, "geometry field"),
      }),
    area: (field: string) =>
      new ExpressionDeclaration<number>({
        function: "area",
        field: requireText(field, "geometry field"),
      }),
  },
  now: () => new ExpressionDeclaration<string>({ function: "now" }),
  inTimeZone: (input: ExpressionInput, timeZone: string) =>
    new ExpressionDeclaration<string>({
      function: "in-time-zone",
      value: inline(input),
      timeZone: requireText(timeZone, "expression time zone"),
    }),
  date: (input: ExpressionInput) => temporalFunction("date", input),
  time: (input: ExpressionInput) => temporalFunction("time", input),
  dateTime: (input: ExpressionInput) => temporalFunction("date-time", input),
  instant: (input: ExpressionInput) => temporalFunction("instant", input),
  yearMonth: (input: ExpressionInput) => temporalFunction("year-month", input),
  value,
  context,
  duration,
});
