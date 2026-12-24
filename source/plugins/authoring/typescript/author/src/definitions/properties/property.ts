import type { DeclarationRef } from "#/contracts/foundation";
import type {
  CanonicalScalar,
  NumberKindState,
  PropertyDeclarationKind,
  QueryDomain,
  StringFormatState,
  TemporalKindState,
  TypeExpressionState,
} from "#/contracts/index";
import {
  LiteralPropertyDeclaration,
  RecordPropertyDeclaration,
  TuplePropertyDeclaration,
  UnionPropertyDeclaration,
} from "#/definitions/properties/advanced";
import {
  type CompositePropertyDeclaration,
  composite,
} from "#/definitions/properties/composite";
import { enumeration } from "#/definitions/properties/enumeration";
import {
  GenericApplicationPropertyDeclaration,
  GenericDefinitionPropertyDeclaration,
} from "#/definitions/properties/generic";
import {
  type BooleanPropertyDeclaration,
  booleanProperty,
  FilePropertyDeclaration,
  formattedStringProperty,
  JsonPropertyDeclaration,
  type NumberPropertyDeclaration,
  type NumberPropertyOptions,
  numberProperty,
  type RangeConstraintInput,
  type StringPropertyDeclaration,
  textProperty,
} from "#/definitions/properties/primitive";
import {
  type TemporalPropertyDeclaration,
  type TemporalPropertyOptions,
  temporalProperty,
} from "#/definitions/properties/temporal";
import type { SchemaFieldMap } from "#/definitions/schemas/field";
import { TypeParameter } from "#/definitions/types/parameter";
import type {
  InferRefFields,
  PropertyRef,
  RefFieldMap,
  SchemaRef,
} from "#/foundation/ref";
import type { ValueDeclaration } from "#/foundation/value-declaration";

export type PropertyInput<T = unknown> =
  | PropertyRef<PropertyDeclarationKind, T, QueryDomain>
  | SchemaRef<RefFieldMap>
  | TypeParameter;

export type InferPropertyInput<T> =
  T extends PropertyRef<PropertyDeclarationKind, infer V, QueryDomain>
    ? V
    : T extends SchemaRef<infer F>
      ? InferRefFields<F>
      : unknown;

type GenericBodyInput<T = unknown> =
  | ValueDeclaration<T, QueryDomain>
  | TypeParameter;

type UnionMemberInput = Readonly<Record<string, PropertyInput>>;
type IntegerOptions = Omit<NumberPropertyOptions, "precision" | "scale">;
type FloatOptions = Omit<
  NumberPropertyOptions,
  "bits" | "unsigned" | "precision" | "scale"
>;
type TemporalScalarKind = Exclude<TemporalKindState, "interval">;

export interface UnionPropertyInput<T extends UnionMemberInput> {
  readonly discriminant: string;
  readonly representation?: "internal" | "adjacent";
  readonly members: T;
}

export interface DecimalPropertyOptions
  extends Omit<NumberPropertyOptions, "precision" | "scale"> {
  readonly precision: number;
  readonly scale: number;
}

export interface NumberFormatOptions extends NumberPropertyOptions {
  readonly kind?: NumberKindState;
}

/** Money in minor units (cents) is an integer amount. */
interface MinorUnitMoneyOptions {
  readonly minorUnits: true;
  readonly currency?: string;
  readonly range?: RangeConstraintInput;
  readonly multipleOf?: number;
}

interface MoneyOptions {
  readonly precision: number;
  readonly scale: number;
  readonly currency?: string;
  readonly range?: RangeConstraintInput;
  readonly multipleOf?: number;
}

interface BoundedHelperOptions {
  readonly min?: number;
  readonly max?: number;
}

function inputExpression(value: PropertyInput): TypeExpressionState {
  if (!("ref" in value)) {
    return { kind: "parameter", parameter: value.toState() };
  }
  return { kind: "reference", target: value.ref() };
}

function bodyExpression(value: GenericBodyInput): TypeExpressionState {
  if (!("ref" in value)) {
    return { kind: "parameter", parameter: value.toState() };
  }
  if (
    "toInlineTypeState" in value &&
    typeof value.toInlineTypeState === "function"
  ) {
    const composite = value as CompositePropertyDeclaration<SchemaFieldMap>;
    return composite.toInlineTypeState();
  }
  if (
    "expressionState" in value &&
    typeof value.expressionState === "function"
  ) {
    const advanced = value as { expressionState(): TypeExpressionState };
    return advanced.expressionState();
  }
  return { kind: "reference", target: value.ref() };
}

function genericParameterName(index: number): string {
  const names = ["T", "X", "Y", "Z", "A", "B", "C", "D"] as const;
  return names[index] ?? `P${index + 1}`;
}

function formatted(format: StringFormatState): StringPropertyDeclaration {
  return formattedStringProperty(format);
}

const stringProperty = Object.assign(
  (): StringPropertyDeclaration => textProperty(),
  {
    text: (): StringPropertyDeclaration => textProperty(),
    format: (format: StringFormatState): StringPropertyDeclaration =>
      formatted(format),
    email: (): StringPropertyDeclaration => formatted("email"),
    url: (): StringPropertyDeclaration => formatted("url"),
    uri: (): StringPropertyDeclaration => formatted("uri"),
    slug: (): StringPropertyDeclaration => formatted("slug"),
    hostname: (): StringPropertyDeclaration => formatted("hostname"),
    ip: (): StringPropertyDeclaration => formatted("ip"),
    ipv4: (): StringPropertyDeclaration => formatted("ipv4"),
    ipv6: (): StringPropertyDeclaration => formatted("ipv6"),
    uuid: (): StringPropertyDeclaration => formatted("uuid"),
    ulid: (): StringPropertyDeclaration => formatted("ulid"),
    base64: (): StringPropertyDeclaration => formatted("base64"),
    hex: (): StringPropertyDeclaration => formatted("hex"),
    jwt: (): StringPropertyDeclaration => formatted("jwt"),
    html: (): StringPropertyDeclaration => formatted("html"),
    markdown: (): StringPropertyDeclaration => formatted("markdown"),
    md: (): StringPropertyDeclaration => formatted("markdown"),
    json: (): StringPropertyDeclaration => formatted("json"),
    yaml: (): StringPropertyDeclaration => formatted("yaml"),
    xml: (): StringPropertyDeclaration => formatted("xml"),
    csv: (): StringPropertyDeclaration => formatted("csv"),
    phone: (): StringPropertyDeclaration => formatted("phone"),
    e164: (): StringPropertyDeclaration => formatted("e164"),
    semver: (): StringPropertyDeclaration => formatted("semver"),
    mimeType: (): StringPropertyDeclaration => formatted("mime-type"),
    locale: (): StringPropertyDeclaration => formatted("locale"),
    languageTag: (): StringPropertyDeclaration => formatted("language-tag"),
    countryCode: (): StringPropertyDeclaration => formatted("country-code"),
    currencyCode: (): StringPropertyDeclaration => formatted("currency-code"),
    path: (): StringPropertyDeclaration => formatted("path"),
    filePath: (): StringPropertyDeclaration => formatted("file-path"),
    fileName: (): StringPropertyDeclaration => formatted("file-name"),
    regex: (): StringPropertyDeclaration => formatted("regex"),
    hexColor: (): StringPropertyDeclaration => formatted("hex-color"),
  },
);

function integer(options: IntegerOptions = {}): NumberPropertyDeclaration {
  return numberProperty("integer", options);
}

function decimal(options: DecimalPropertyOptions): NumberPropertyDeclaration {
  return numberProperty("decimal", options);
}

function float(options: FloatOptions = {}): NumberPropertyDeclaration {
  return numberProperty("float", options);
}

function double(options: FloatOptions = {}): NumberPropertyDeclaration {
  return numberProperty("double", options);
}

function formattedNumber(
  format: string,
  options: NumberFormatOptions = {},
): NumberPropertyDeclaration {
  const { kind = "number", ...rest } = options;
  return numberProperty(kind, { ...rest, format });
}

function boundedNumber(
  format: string,
  range: RangeConstraintInput,
  kind: NumberKindState = "number",
): NumberPropertyDeclaration {
  return formattedNumber(format, { kind, range });
}

const numberApi = Object.assign(
  (): NumberPropertyDeclaration => numberProperty("number"),
  {
    format: formattedNumber,
    integer,
    decimal,
    float,
    double,
    int8: (): NumberPropertyDeclaration =>
      integer({ format: "int8", bits: 8, unsigned: false }),
    int16: (): NumberPropertyDeclaration =>
      integer({ format: "int16", bits: 16, unsigned: false }),
    int32: (): NumberPropertyDeclaration =>
      integer({ format: "int32", bits: 32, unsigned: false }),
    int64: (): NumberPropertyDeclaration =>
      integer({ format: "int64", bits: 64, unsigned: false }),
    uint8: (): NumberPropertyDeclaration =>
      integer({ format: "uint8", bits: 8, unsigned: true }),
    uint16: (): NumberPropertyDeclaration =>
      integer({ format: "uint16", bits: 16, unsigned: true }),
    uint32: (): NumberPropertyDeclaration =>
      integer({ format: "uint32", bits: 32, unsigned: true }),
    uint64: (): NumberPropertyDeclaration =>
      integer({ format: "uint64", bits: 64, unsigned: true }),
    float32: (): NumberPropertyDeclaration => float({ format: "float32" }),
    float64: (): NumberPropertyDeclaration => double({ format: "float64" }),
    positive: (): NumberPropertyDeclaration => formattedNumber("positive"),
    nonNegative: (): NumberPropertyDeclaration =>
      boundedNumber("non-negative", { min: 0 }),
    negative: (): NumberPropertyDeclaration => formattedNumber("negative"),
    nonPositive: (): NumberPropertyDeclaration =>
      boundedNumber("non-positive", { max: 0 }),
    positiveInteger: (): NumberPropertyDeclaration =>
      boundedNumber("positive-integer", { min: 1 }, "integer"),
    nonNegativeInteger: (): NumberPropertyDeclaration =>
      boundedNumber("non-negative-integer", { min: 0 }, "integer"),
    negativeInteger: (): NumberPropertyDeclaration =>
      boundedNumber("negative-integer", { max: -1 }, "integer"),
    nonPositiveInteger: (): NumberPropertyDeclaration =>
      boundedNumber("non-positive-integer", { max: 0 }, "integer"),
    percentage: (): NumberPropertyDeclaration =>
      boundedNumber("percentage", { min: 0, max: 100 }),
    probability: (): NumberPropertyDeclaration =>
      boundedNumber("probability", { min: 0, max: 1 }),
    ratio: (): NumberPropertyDeclaration => formattedNumber("ratio"),
    latitude: (): NumberPropertyDeclaration =>
      boundedNumber("latitude", { min: -90, max: 90 }),
    longitude: (): NumberPropertyDeclaration =>
      boundedNumber("longitude", { min: -180, max: 180 }),
    port: (): NumberPropertyDeclaration =>
      boundedNumber("port", { min: 0, max: 65535 }, "integer"),
    httpStatus: (): NumberPropertyDeclaration =>
      boundedNumber("http-status", { min: 100, max: 599 }, "integer"),
    counter: (): NumberPropertyDeclaration =>
      boundedNumber("counter", { min: 0 }, "integer"),
    quantity: (): NumberPropertyDeclaration =>
      boundedNumber("quantity", { min: 0 }),
    money: (
      options: MoneyOptions | MinorUnitMoneyOptions,
    ): NumberPropertyDeclaration =>
      "minorUnits" in options
        ? numberProperty("integer", { ...options, format: "money" })
        : decimal({ ...options, format: "money" }),
    rating: (options: BoundedHelperOptions = {}): NumberPropertyDeclaration =>
      boundedNumber("rating", {
        min: options.min ?? 0,
        max: options.max ?? 5,
      }),
    score: (options: BoundedHelperOptions = {}): NumberPropertyDeclaration =>
      boundedNumber("score", {
        min: options.min ?? 0,
        max: options.max ?? 100,
      }),
    year: (): NumberPropertyDeclaration =>
      boundedNumber("year", { min: 1, max: 9999 }, "integer"),
    month: (): NumberPropertyDeclaration =>
      boundedNumber("month", { min: 1, max: 12 }, "integer"),
    day: (): NumberPropertyDeclaration =>
      boundedNumber("day", { min: 1, max: 31 }, "integer"),
    hour: (): NumberPropertyDeclaration =>
      boundedNumber("hour", { min: 0, max: 23 }, "integer"),
    minute: (): NumberPropertyDeclaration =>
      boundedNumber("minute", { min: 0, max: 59 }, "integer"),
    second: (): NumberPropertyDeclaration =>
      boundedNumber("second", { min: 0, max: 59 }, "integer"),
  },
);

function temporalScalar(
  kind: TemporalScalarKind,
  options: TemporalPropertyOptions = {},
): TemporalPropertyDeclaration<string> {
  return temporalProperty<string>(kind, options);
}

function intervalProperty(
  point: PropertyRef<"temporal", unknown, "temporal">,
  options: TemporalPropertyOptions = {},
): TemporalPropertyDeclaration<{
  readonly start: string;
  readonly end: string;
}> {
  return temporalProperty("interval", options, point);
}

const temporalApi = Object.freeze({
  date: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("date", options),
  time: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("time", options),
  datetime: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("date-time", options),
  instant: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("instant", options),
  zonedDatetime: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("zoned-date-time", options),
  duration: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("duration", options),
  interval: intervalProperty,
  yearMonth: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("year-month", options),
  monthDay: (options: TemporalPropertyOptions = {}) =>
    temporalScalar("month-day", options),
});

function literalProperty<const T extends CanonicalScalar | null>(
  value: T,
): LiteralPropertyDeclaration<T> {
  return new LiteralPropertyDeclaration(value);
}

function compositeProperty<const T extends SchemaFieldMap>(
  fields: T,
): CompositePropertyDeclaration<T> {
  return composite(fields);
}

function unionProperty<const T extends UnionMemberInput>(
  value: UnionPropertyInput<T>,
): UnionPropertyDeclaration<InferPropertyInput<T[keyof T]>> {
  const members: Record<string, TypeExpressionState> = {};
  for (const key of Object.keys(value.members).sort()) {
    const member = value.members[key];
    if (member === undefined) {
      throw new TypeError(`union member ${key} was not registered`);
    }
    members[key] = inputExpression(member);
  }
  return new UnionPropertyDeclaration(
    value.discriminant,
    members,
    value.representation,
  );
}

function recordProperty<V>(
  keys: PropertyRef<"primitive", string | number, QueryDomain>,
  values: PropertyInput<V>,
): RecordPropertyDeclaration<V> {
  return new RecordPropertyDeclaration(
    inputExpression(keys),
    inputExpression(values),
  );
}

function tupleProperty<
  const T extends readonly [PropertyInput, ...PropertyInput[]],
>(
  ...items: T
): TuplePropertyDeclaration<{
  readonly [K in keyof T]: InferPropertyInput<T[K]>;
}> {
  return new TuplePropertyDeclaration(items.map(inputExpression));
}

function defineGenericProperty<T>(
  factory: (...parameters: TypeParameter[]) => ValueDeclaration<T, QueryDomain>,
): GenericDefinitionPropertyDeclaration<T> {
  const arity = factory.length;
  if (arity < 1) {
    throw new TypeError(
      "property.generic.define requires explicit positional callback parameters",
    );
  }
  const parameters = Array.from(
    { length: arity },
    (_, index) => new TypeParameter(genericParameterName(index)),
  );
  const body = factory(...parameters);
  return new GenericDefinitionPropertyDeclaration(
    parameters,
    bodyExpression(body),
  );
}

function applyGenericProperty(
  target: PropertyRef<"generic", unknown, "complex">,
  arguments_: readonly PropertyInput[],
): GenericApplicationPropertyDeclaration<unknown> {
  return new GenericApplicationPropertyDeclaration(
    target,
    arguments_.map(inputExpression),
  );
}

const genericProperty = Object.freeze({
  define: defineGenericProperty,
  apply: applyGenericProperty,
});

export const property = Object.freeze({
  string: stringProperty,
  number: numberApi,
  boolean: (): BooleanPropertyDeclaration => booleanProperty(),
  file: (
    mediaTypes: readonly string[],
    options: { readonly maxBytes?: number } = {},
  ): FilePropertyDeclaration =>
    new FilePropertyDeclaration(mediaTypes, options.maxBytes),
  json: (document?: DeclarationRef<"schema">): JsonPropertyDeclaration =>
    new JsonPropertyDeclaration(document),
  temporal: temporalApi,
  literal: literalProperty,
  enum: enumeration,
  composite: compositeProperty,
  union: unionProperty,
  record: recordProperty,
  tuple: tupleProperty,
  generic: genericProperty,
});
