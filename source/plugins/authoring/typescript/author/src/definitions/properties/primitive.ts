import type { DeclarationRef } from "#/contracts/foundation";
import type {
  BooleanPropertyState,
  FilePropertyState,
  JsonPropertyState,
  CanonicalValue,
  LengthConstraintState,
  NumberKindState,
  NumberPropertyState,
  PatternConstraintState,
  RangeConstraintState,
  StringFormatState,
  StringKindState,
  StringPropertyState,
} from "#/contracts/index";
import { STRING_FORMATS } from "#/contracts/index";
import { requireText } from "#/foundation/metadata";
import { PropertyDeclarationBase } from "#/definitions/properties/base";

export type LengthConstraintInput =
  | { readonly exact: number; readonly min?: never; readonly max?: never }
  | { readonly exact?: never; readonly min?: number; readonly max?: number };

export interface RangeConstraintInput {
  readonly min?: number;
  readonly max?: number;
}

export interface PatternConstraintInput {
  readonly match?: readonly string[];
  readonly starts?: readonly string[];
  readonly ends?: readonly string[];
  readonly allow?: readonly string[];
  readonly deny?: readonly string[];
}

export interface NumberPropertyOptions {
  readonly format?: string;
  readonly range?: RangeConstraintInput;
  readonly multipleOf?: number;
  readonly bits?: number;
  readonly unsigned?: boolean;
  readonly precision?: number;
  readonly scale?: number;
  /** ISO 4217 code; money properties only. */
  readonly currency?: string;
  /** The amount counts minor units (cents); money properties only, and integer. */
  readonly minorUnits?: true;
}

const opaqueStringFormats = new Set(["uuid", "ulid", "base64", "hex", "jwt"]);

function lengthConstraint(value: LengthConstraintInput): LengthConstraintState {
  const exact = value.exact;
  const min = value.min;
  const max = value.max;
  if (exact !== undefined) {
    if (!Number.isInteger(exact) || exact < 0) {
      throw new TypeError("length exact must be a non-negative integer");
    }
    return { exact };
  }
  if (min === undefined && max === undefined) {
    throw new TypeError("length requires exact or at least one of min/max");
  }
  for (const [name, item] of [
    ["min", min],
    ["max", max],
  ] as const) {
    if (item !== undefined && (!Number.isInteger(item) || item < 0)) {
      throw new TypeError(`length ${name} must be a non-negative integer`);
    }
  }
  if (min !== undefined && max !== undefined && min > max) {
    throw new TypeError("length min must not exceed max");
  }
  return {
    ...(min === undefined ? {} : { min }),
    ...(max === undefined ? {} : { max }),
  };
}

function rangeConstraint(value: RangeConstraintInput): RangeConstraintState {
  if (value.min === undefined && value.max === undefined) {
    throw new TypeError("range requires at least one of min/max");
  }
  if (
    value.min !== undefined &&
    value.max !== undefined &&
    value.min > value.max
  ) {
    throw new TypeError("range min must not exceed max");
  }
  return {
    ...(value.min === undefined ? {} : { min: value.min }),
    ...(value.max === undefined ? {} : { max: value.max }),
  };
}

function patternConstraint(
  value: PatternConstraintInput,
): PatternConstraintState {
  const result: Record<string, readonly string[]> = {};
  for (const name of ["match", "starts", "ends", "allow", "deny"] as const) {
    const entries = value[name];
    if (entries === undefined) continue;
    if (entries.length === 0) {
      throw new TypeError(`pattern ${name} must not be empty`);
    }
    const normalized = entries.map((entry) =>
      requireText(entry, `pattern ${name} entry`),
    );
    if (new Set(normalized).size !== normalized.length) {
      throw new TypeError(`pattern ${name} entries must be unique`);
    }
    result[name] = [...normalized].sort();
  }
  if (Object.keys(result).length === 0) {
    throw new TypeError("pattern requires at least one matching constraint");
  }
  return result;
}

export class StringPropertyDeclaration extends PropertyDeclarationBase<
  "primitive",
  string,
  "string"
> {
  readonly #stringKind: StringKindState;
  readonly #format: StringFormatState | undefined;
  private _length: LengthConstraintState | undefined;
  private _pattern: PatternConstraintState | undefined;

  constructor(kind: StringKindState, format?: StringFormatState) {
    super("primitive");
    this.#stringKind = kind;
    if (kind === "text" && format !== undefined) {
      throw new TypeError("text string properties must not define a format");
    }
    if (kind === "format" && format === undefined) {
      throw new TypeError("formatted string properties require a format");
    }
    if (
      format !== undefined &&
      !(STRING_FORMATS as readonly string[]).includes(format)
    ) {
      throw new TypeError(
        `unknown string format ${JSON.stringify(format)}; use text with a pattern instead`,
      );
    }
    this.#format = format;
  }

  length(value: LengthConstraintInput): this {
    if (this.#format !== undefined && opaqueStringFormats.has(this.#format)) {
      throw new TypeError(
        `opaque string format ${JSON.stringify(this.#format)} cannot define length`,
      );
    }
    this._length = lengthConstraint(value);
    return this;
  }

  pattern(value: PatternConstraintInput): this {
    if (this.#format !== undefined && opaqueStringFormats.has(this.#format)) {
      throw new TypeError(
        `opaque string format ${JSON.stringify(this.#format)} cannot define pattern`,
      );
    }
    this._pattern = patternConstraint(value);
    return this;
  }

  override toState(): StringPropertyState {
    return {
      identity: this.identity,
      kind: "primitive",
      type: "string",
      primitiveKind: this.#stringKind,
      ...(this.#format === undefined ? {} : { format: this.#format }),
      ...(this._length === undefined ? {} : { length: { ...this._length } }),
      ...(this._pattern === undefined
        ? {}
        : {
            pattern: Object.fromEntries(
              Object.entries(this._pattern).map(([key, entries]) => [
                key,
                [...entries],
              ]),
            ) as PatternConstraintState,
          }),
      ...this.propertyMetadataState(),
    };
  }
}

export class NumberPropertyDeclaration extends PropertyDeclarationBase<
  "primitive",
  number,
  "number"
> {
  readonly #numberKind: NumberKindState;
  readonly #format: string | undefined;
  readonly #bits: number | undefined;
  readonly #unsigned: boolean | undefined;
  readonly #precision: number | undefined;
  readonly #scale: number | undefined;
  readonly #currency: string | undefined;
  readonly #minorUnits: true | undefined;
  private _range: RangeConstraintState | undefined;
  private _multipleOf: number | undefined;

  constructor(kind: NumberKindState, options: NumberPropertyOptions = {}) {
    super("primitive");
    this.#numberKind = kind;
    this.#format =
      options.format === undefined
        ? undefined
        : requireText(options.format, "number format");

    if (kind === "integer") {
      if (options.precision !== undefined || options.scale !== undefined) {
        throw new TypeError(
          "integer number properties cannot define precision or scale",
        );
      }
    } else if (options.bits !== undefined || options.unsigned !== undefined) {
      throw new TypeError(
        "bits and unsigned are only valid for integer number properties",
      );
    }

    if (options.bits !== undefined) {
      if (!Number.isInteger(options.bits) || options.bits <= 0) {
        throw new TypeError("number bits must be a positive integer");
      }
    }

    if (kind === "decimal") {
      if (options.precision === undefined || options.scale === undefined) {
        throw new TypeError(
          "decimal number properties require precision and scale",
        );
      }
      if (!Number.isInteger(options.precision) || options.precision <= 0) {
        throw new TypeError("decimal precision must be a positive integer");
      }
      if (!Number.isInteger(options.scale) || options.scale < 0) {
        throw new TypeError("decimal scale must be a non-negative integer");
      }
      if (options.scale > options.precision) {
        throw new TypeError("decimal scale must not exceed precision");
      }
    } else if (options.precision !== undefined || options.scale !== undefined) {
      throw new TypeError(
        "precision and scale are only valid for decimal number properties",
      );
    }

    if (
      (options.currency !== undefined || options.minorUnits) &&
      options.format !== "money"
    ) {
      throw new TypeError(
        "currency and minorUnits are only valid for money properties",
      );
    }
    if (options.format === "money") {
      if (options.minorUnits && kind !== "integer") {
        throw new TypeError("money in minor units must be an integer");
      }
      if (!options.minorUnits && kind !== "decimal") {
        throw new TypeError("money in major units must be a decimal");
      }
    }
    if (
      options.currency !== undefined &&
      !/^[A-Z]{3}$/.test(options.currency)
    ) {
      throw new TypeError("currency must be an ISO 4217 code such as KES");
    }
    this.#currency = options.currency;
    this.#minorUnits = options.minorUnits;
    this.#bits = options.bits;
    this.#unsigned = options.unsigned;
    this.#precision = options.precision;
    this.#scale = options.scale;
    if (options.range !== undefined)
      this._range = rangeConstraint(options.range);
    if (options.multipleOf !== undefined) this.multipleOf(options.multipleOf);
  }

  range(value: RangeConstraintInput): this {
    this._range = rangeConstraint(value);
    return this;
  }

  between(min: number, max: number): this {
    return this.range({ min, max });
  }

  atLeast(min: number): this {
    return this.range({ min });
  }

  atMost(max: number): this {
    return this.range({ max });
  }

  multipleOf(value: number): this {
    if (!Number.isFinite(value) || value <= 0) {
      throw new TypeError("multipleOf must be a positive finite number");
    }
    this._multipleOf = value;
    return this;
  }

  override toState(): NumberPropertyState {
    return {
      identity: this.identity,
      kind: "primitive",
      type: "number",
      primitiveKind: this.#numberKind,
      ...(this.#format === undefined ? {} : { format: this.#format }),
      ...(this._range === undefined ? {} : { range: { ...this._range } }),
      ...(this._multipleOf === undefined
        ? {}
        : { multipleOf: this._multipleOf }),
      ...(this.#bits === undefined ? {} : { bits: this.#bits }),
      ...(this.#unsigned === undefined ? {} : { unsigned: this.#unsigned }),
      ...(this.#precision === undefined ? {} : { precision: this.#precision }),
      ...(this.#scale === undefined ? {} : { scale: this.#scale }),
      ...(this.#currency === undefined ? {} : { currency: this.#currency }),
      ...(this.#minorUnits === undefined ? {} : { minorUnits: true }),
      ...this.propertyMetadataState(),
    };
  }
}

export class BooleanPropertyDeclaration extends PropertyDeclarationBase<
  "primitive",
  boolean,
  "scalar"
> {
  constructor() {
    super("primitive");
  }

  override toState(): BooleanPropertyState {
    return {
      identity: this.identity,
      kind: "primitive",
      type: "boolean",
      ...this.propertyMetadataState(),
    };
  }
}

export class FilePropertyDeclaration extends PropertyDeclarationBase<
  "primitive",
  Uint8Array,
  "scalar"
> {
  readonly #mediaTypes: readonly string[];
  readonly #maxBytes: number | undefined;

  constructor(mediaTypes: readonly string[], maxBytes?: number) {
    super("primitive");
    if (mediaTypes.length === 0) {
      throw new TypeError("A file property names the media types it accepts");
    }
    this.#mediaTypes = [...mediaTypes];
    this.#maxBytes = maxBytes;
  }

  override toState(): FilePropertyState {
    return {
      identity: this.identity,
      kind: "primitive",
      type: "file",
      mediaTypes: this.#mediaTypes,
      ...(this.#maxBytes === undefined ? {} : { maxBytes: this.#maxBytes }),
      ...this.propertyMetadataState(),
    };
  }
}

export class JsonPropertyDeclaration extends PropertyDeclarationBase<
  "primitive",
  unknown,
  "scalar"
> {
  readonly #document: DeclarationRef<"schema"> | undefined;

  constructor(document?: DeclarationRef<"schema">) {
    super("primitive");
    this.#document = document;
  }

  override toState(): JsonPropertyState {
    return {
      identity: this.identity,
      kind: "primitive",
      type: "json",
      ...(this.#document === undefined ? {} : { document: this.#document }),
      ...this.propertyMetadataState(),
    };
  }
}

export function textProperty(): StringPropertyDeclaration {
  return new StringPropertyDeclaration("text");
}

export function formattedStringProperty(
  format: StringFormatState,
): StringPropertyDeclaration {
  return new StringPropertyDeclaration("format", format);
}

export function numberProperty(
  kind: NumberKindState = "number",
  options: NumberPropertyOptions = {},
): NumberPropertyDeclaration {
  return new NumberPropertyDeclaration(kind, options);
}

export function booleanProperty(): BooleanPropertyDeclaration {
  return new BooleanPropertyDeclaration();
}

export function canonicalExamples(
  values: readonly CanonicalValue[],
): CanonicalValue[] {
  return [...values];
}
