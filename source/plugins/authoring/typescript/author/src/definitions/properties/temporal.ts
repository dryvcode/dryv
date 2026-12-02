import type {
  TemporalBoundState,
  TemporalDirectionRuleState,
  TemporalDurationState,
  TemporalKindState,
  TemporalPrecisionState,
  TemporalPropertyState,
  TemporalRangeState,
  TemporalValueState,
} from "#/contracts/index";
import { requireText } from "#/foundation/metadata";
import { ExpressionRef, type PropertyRef } from "#/foundation/ref";
import { PropertyDeclarationBase } from "#/definitions/properties/base";

export interface TemporalIntervalValue {
  readonly start: string;
  readonly end: string;
}

export type TemporalBoundInput =
  | string
  | TemporalValueState
  | TemporalDurationState
  | ExpressionRef;

export interface TemporalRangeInput {
  readonly min?: TemporalBoundInput;
  readonly max?: TemporalBoundInput;
}

export interface TemporalPropertyOptions {
  readonly precision?: TemporalPrecisionState;
  readonly range?: TemporalRangeInput;
  readonly past?: TemporalDirectionRuleState;
  readonly future?: TemporalDirectionRuleState;
  readonly timeZone?: string;
}

function boundState(value: TemporalBoundInput): TemporalBoundState {
  if (value instanceof ExpressionRef) return value.ref();
  if (typeof value === "string") return value;
  return { ...value };
}

function cloneRange(value: TemporalRangeInput): TemporalRangeState {
  return {
    ...(value.min === undefined ? {} : { min: boundState(value.min) }),
    ...(value.max === undefined ? {} : { max: boundState(value.max) }),
  };
}

function cloneDirection(
  value: TemporalDirectionRuleState,
): TemporalDirectionRuleState {
  return value === true ? true : { ...value };
}

export class TemporalPropertyDeclaration<
  T = string,
> extends PropertyDeclarationBase<"temporal", T, "temporal"> {
  readonly #temporalKind: TemporalKindState;
  readonly #point: PropertyRef<"temporal", unknown, "temporal"> | undefined;
  private _precision?: TemporalPrecisionState;
  private _range?: TemporalRangeState;
  private _past?: TemporalDirectionRuleState;
  private _future?: TemporalDirectionRuleState;
  private _timeZone?: string;

  constructor(
    kind: TemporalKindState,
    options: TemporalPropertyOptions = {},
    point?: PropertyRef<"temporal", unknown, "temporal">,
  ) {
    super("temporal");
    this.#temporalKind = kind;
    this.#point = point;
    if (options.precision !== undefined) this.precision(options.precision);
    if (options.range !== undefined) this.range(options.range);
    if (options.past !== undefined) this.past(options.past);
    if (options.future !== undefined) this.future(options.future);
    if (options.timeZone !== undefined) this.timeZone(options.timeZone);
  }

  temporalKind(): TemporalKindState {
    return this.#temporalKind;
  }

  precision(value: TemporalPrecisionState): this {
    if (
      this.#temporalKind !== "instant" &&
      this.#temporalKind !== "zoned-date-time"
    ) {
      throw new TypeError(
        `precision is not valid for temporal kind ${JSON.stringify(this.#temporalKind)}`,
      );
    }
    this._precision = value;
    return this;
  }

  range(value: TemporalRangeInput): this {
    if (value.min === undefined && value.max === undefined) {
      throw new TypeError("temporal range requires at least one of min/max");
    }
    this._range = cloneRange(value);
    return this;
  }

  past(value: TemporalDirectionRuleState = true): this {
    if (this._future !== undefined) {
      throw new TypeError(
        "temporal properties cannot require both past and future",
      );
    }
    this._past = cloneDirection(value);
    return this;
  }

  future(value: TemporalDirectionRuleState = true): this {
    if (this._past !== undefined) {
      throw new TypeError(
        "temporal properties cannot require both past and future",
      );
    }
    this._future = cloneDirection(value);
    return this;
  }

  timeZone(value: string): this {
    this._timeZone = requireText(value, "temporal time zone");
    return this;
  }

  override toState(): TemporalPropertyState {
    if (
      (this.#temporalKind === "instant" ||
        this.#temporalKind === "zoned-date-time") &&
      this._precision === undefined
    ) {
      throw new TypeError(
        `${this.#temporalKind} temporal properties require precision`,
      );
    }
    if (
      this.#temporalKind !== "instant" &&
      this.#temporalKind !== "zoned-date-time" &&
      this._precision !== undefined
    ) {
      throw new TypeError(
        `precision is not valid for temporal kind ${JSON.stringify(this.#temporalKind)}`,
      );
    }
    if (this.#temporalKind === "interval" && this.#point === undefined) {
      throw new TypeError(
        "interval temporal properties require a point property",
      );
    }
    if (this.#temporalKind !== "interval" && this.#point !== undefined) {
      throw new TypeError(
        "point is only valid for interval temporal properties",
      );
    }

    return {
      identity: this.identity,
      kind: "temporal",
      temporalKind: this.#temporalKind,
      ...(this._precision === undefined ? {} : { precision: this._precision }),
      ...(this.#point === undefined ? {} : { point: this.#point.ref() }),
      ...(this._range === undefined ? {} : { range: this._range }),
      ...(this._past === undefined ? {} : { past: cloneDirection(this._past) }),
      ...(this._future === undefined
        ? {}
        : { future: cloneDirection(this._future) }),
      ...(this._timeZone === undefined ? {} : { timeZone: this._timeZone }),
      ...this.propertyMetadataState(),
    };
  }
}

export function temporalProperty<T = string>(
  kind: TemporalKindState,
  options: TemporalPropertyOptions = {},
  point?: PropertyRef<"temporal", unknown, "temporal">,
): TemporalPropertyDeclaration<T> {
  return new TemporalPropertyDeclaration<T>(kind, options, point);
}
