import type { DeclarationRef } from "#/contracts/foundation";
import type {
  CanonicalValue,
  CompositeFieldState,
  DeferredRelationState,
  ExplanationKindState,
  ExplanationState,
  FieldPolicyState,
  FieldQueryState,
  FieldRelationState,
  GeometrySpec,
  GeometryTargetState,
  IntrinsicValueTargetKind,
  IntrinsicValueTargetState,
  PropertyDeclarationKind,
  QueryDomain,
  QueryOperatorState,
  RelatedFieldState,
  RelationCardinalityState,
  RelationLifecycleState,
  SchemaFieldState,
  TypeExpressionState,
} from "#/contracts/index";
import type { LengthConstraintInput } from "#/definitions/properties/primitive";
import type { FieldSourceDeclaration } from "#/definitions/schemas/source";
import type { TypeParameter } from "#/definitions/types/parameter";
import { requirePresent, requireText } from "#/foundation/metadata";
import {
  ExpressionRef,
  type InferRefFields,
  type PolicyRef,
  type PropertyRef,
  type RefFieldMap,
  type RefFieldMeta,
  SchemaFieldRef,
  type SchemaRef,
} from "#/foundation/ref";

export type FieldMutationMode =
  | "mutable"
  | "create-only"
  | "system"
  | "context"
  | "transition";

export interface SchemaFieldLike<
  T = unknown,
  D extends QueryDomain = QueryDomain,
  M extends RefFieldMeta = RefFieldMeta,
> {
  readonly __value?: T;
  readonly __queryDomain?: D;
  readonly __fieldMeta?: M;
  isOptional(): boolean;
  toState(owner?: DeclarationRef<"schema">): SchemaFieldState;
  toCompositeState(): CompositeFieldState;
  toInlineTypeState(): TypeExpressionState;
}

export type SchemaFieldMap = Readonly<Record<string, SchemaFieldLike>>;

export type BaseQueryOperator = "equal" | "notEqual" | "in" | "notIn";
export type StringQueryOperator =
  | BaseQueryOperator
  | "contains"
  | "startsWith"
  | "endsWith";
export type NumberQueryOperator =
  | BaseQueryOperator
  | "greaterThan"
  | "greaterThanOrEqual"
  | "lessThan"
  | "lessThanOrEqual"
  | "between";
export type TemporalQueryOperator =
  | BaseQueryOperator
  | "before"
  | "after"
  | "between";
export type OptionalQueryOperator = "exists" | "notExists";
export type NullableQueryOperator = "isNull" | "isNotNull";
export type ArrayQueryOperator =
  | "contains"
  | "containsAny"
  | "containsAll"
  | "isEmpty"
  | "isNotEmpty";

export type QueryOperatorFor<D extends QueryDomain> = D extends "string"
  ? StringQueryOperator
  : D extends "number"
    ? NumberQueryOperator
    : D extends "temporal"
      ? TemporalQueryOperator
      : D extends "scalar"
        ? BaseQueryOperator
        : never;

export type QueryOperatorForUsage<
  D extends QueryDomain,
  O extends boolean,
  N extends boolean,
  A extends boolean,
> =
  | QueryOperatorFor<D>
  | (O extends true ? OptionalQueryOperator : never)
  | (N extends true ? NullableQueryOperator : never)
  | (A extends true ? ArrayQueryOperator : never);

export interface FieldQueryOptions<
  D extends QueryDomain,
  O extends boolean = false,
  N extends boolean = false,
  A extends boolean = false,
> {
  readonly filter?: readonly QueryOperatorForUsage<D, O, N, A>[] | "*";
  readonly sort?: boolean;
  readonly search?: D extends "string" ? boolean : false;
  readonly allowNested?: D extends "complex" ? boolean : false;
  /** default: selected unless narrowed. optional: selectable on request. never: never selectable. */
  readonly select?: "default" | "optional" | "never";
}

export interface FieldRelationInput {
  readonly description?: string;
  readonly enforcement?: "foreign-key" | "reference";
  readonly resolver?: {
    readonly application: { ref(): DeclarationRef<"application"> };
    readonly operation: { ref(): DeclarationRef<"operation"> };
  };
  readonly target: SchemaFieldReferenceInput;
  readonly cardinality: RelationCardinalityState;
  readonly onDelete?: RelationLifecycleState;
  readonly onUpdate?: RelationLifecycleState;
}

export interface RelatedFieldInput {
  readonly via: SchemaFieldReferenceInput;
  readonly inverse?: SchemaFieldReferenceInput;
  readonly cardinality?: RelationCardinalityState;
}

/**
 * A field of the schema that owns the relation, resolved when the schema is built:
 * `relation({ target: self("id"), ... })`. It needs no lazy callback and no type annotation, so
 * self-referencing fields (parent, supersedes) avoid TypeScript's circular-inference limit.
 */
export class SelfFieldRef {
  readonly field: string;

  constructor(field: string) {
    if (!field.trim()) throw new TypeError("self field must not be empty");
    this.field = field;
  }
}

export function self(field: string): SelfFieldRef {
  return new SelfFieldRef(field);
}

/** A field handle, a lazy handle for forward references, or `self(field)` for the owning schema. */
export type SchemaFieldReferenceInput =
  | SchemaFieldRef<unknown>
  | SelfFieldRef
  | (() => SchemaFieldRef<unknown>);

function resolveSchemaFieldReference(
  value: SchemaFieldReferenceInput,
  owner?: DeclarationRef<"schema">,
): SchemaFieldRef<unknown> {
  if (value instanceof SelfFieldRef) {
    if (owner === undefined) {
      throw new TypeError(
        "self() can only be resolved while building a schema",
      );
    }
    return new SchemaFieldRef(owner, value.field);
  }
  return typeof value === "function" ? value() : value;
}

export class IntrinsicValueTarget<
  K extends IntrinsicValueTargetKind = IntrinsicValueTargetKind,
> {
  readonly kind: K;

  constructor(kind: K) {
    this.kind = kind;
  }

  toState(): IntrinsicValueTargetState {
    return { kind: this.kind };
  }
}

export function unknown(): IntrinsicValueTarget<"unknown"> {
  return new IntrinsicValueTarget("unknown");
}

export function dynamic(): IntrinsicValueTarget<"dynamic"> {
  return new IntrinsicValueTarget("dynamic");
}

export class GeometryTarget {
  readonly #spec: GeometrySpec;

  constructor(spec: GeometrySpec) {
    if (!Number.isInteger(spec.srid) || spec.srid < 0 || spec.srid > 998999) {
      throw new TypeError(
        "geometry SRID must be an integer between 0 and 998999",
      );
    }
    this.#spec = { ...spec };
  }

  toState(): GeometryTargetState {
    return { kind: "geometry", geometry: { ...this.#spec } };
  }
}

export function geometry(spec: GeometrySpec): GeometryTarget {
  return new GeometryTarget(spec);
}

type DirectValueTarget = IntrinsicValueTarget | GeometryTarget;

type AnyRegisteredTarget =
  | PropertyRef<PropertyDeclarationKind, unknown, QueryDomain>
  | SchemaRef<RefFieldMap>;

type ShapeChangingMethod = "required" | "optional" | "nullable" | "array";
export type QueriedField<T> = Omit<T, ShapeChangingMethod>;

function arrayBounds(value: LengthConstraintInput): {
  readonly min?: number;
  readonly max?: number;
} {
  if (value.exact !== undefined) {
    if (!Number.isInteger(value.exact) || value.exact < 0) {
      throw new TypeError("array exact length must be a non-negative integer");
    }
    return { min: value.exact, max: value.exact };
  }
  if (value.min === undefined && value.max === undefined) {
    throw new TypeError(
      "array length requires exact or at least one of min/max",
    );
  }
  for (const [name, item] of [
    ["min", value.min],
    ["max", value.max],
  ] as const) {
    if (item !== undefined && (!Number.isInteger(item) || item < 0)) {
      throw new TypeError(
        `array ${name} length must be a non-negative integer`,
      );
    }
  }
  if (
    value.min !== undefined &&
    value.max !== undefined &&
    value.min > value.max
  ) {
    throw new TypeError("array min length must not exceed max");
  }
  return {
    ...(value.min === undefined ? {} : { min: value.min }),
    ...(value.max === undefined ? {} : { max: value.max }),
  };
}

export class SchemaFieldSpec<
  T,
  D extends QueryDomain = "complex",
  O extends boolean = false,
  N extends boolean = false,
  A extends boolean = false,
  M extends FieldMutationMode = "mutable",
  Q extends boolean = false,
  S extends boolean = false,
  R extends boolean = false,
> {
  declare readonly __value?: T;
  declare readonly __queryDomain?: D;
  declare readonly __fieldMeta?: {
    readonly queryDomain: D;
    readonly optional: O;
    readonly nullable: N;
    readonly array: A;
    readonly mutation: M;
    readonly query: Q;
    readonly sensitive: S;
    readonly related: R;
  };
  readonly #target?: AnyRegisteredTarget;
  readonly #lazySchema?: () => SchemaRef<RefFieldMap>;
  readonly #intrinsic?: DirectValueTarget;
  readonly #parameter?: TypeParameter;
  private _optional = false;
  private _nullable = false;
  private _array?: { readonly min?: number; readonly max?: number };
  private _default?: SchemaFieldState["default"];
  private _mutation?: "create-only" | "system" | "context" | "transition";
  private _query?: FieldQueryState;
  private _sensitive = false;
  private _policy?: FieldPolicyState;
  private _description?: string;
  private _renamedFrom?: string;
  private _copiedFrom?: SchemaFieldRef;
  private _relation?: (owner?: DeclarationRef<"schema">) => FieldRelationState;
  private _deferredRelation?: DeferredRelationState;
  private _related?: (owner?: DeclarationRef<"schema">) => RelatedFieldState;
  private _sources?: Readonly<Record<string, FieldSourceDeclaration>>;
  private _generated?: DeclarationRef<"expression">;
  private _tags: string[] = [];
  private _explanations: ExplanationState[] = [];

  private constructor(origin: {
    readonly target?: AnyRegisteredTarget;
    readonly lazySchema?: () => SchemaRef<RefFieldMap>;
    readonly intrinsic?: DirectValueTarget;
    readonly parameter?: TypeParameter;
  }) {
    if (origin.target !== undefined) this.#target = origin.target;
    if (origin.lazySchema !== undefined) this.#lazySchema = origin.lazySchema;
    if (origin.intrinsic !== undefined) this.#intrinsic = origin.intrinsic;
    if (origin.parameter !== undefined) this.#parameter = origin.parameter;

    const count = [
      this.#target,
      this.#lazySchema,
      this.#intrinsic,
      this.#parameter,
    ].filter((value) => value !== undefined).length;
    if (count !== 1) {
      throw new TypeError(
        "field requires exactly one registered property/schema ref, lazy schema ref, intrinsic, or generic parameter",
      );
    }
  }

  static property<T, D extends QueryDomain>(
    value: PropertyRef<PropertyDeclarationKind, T, D>,
  ): SchemaFieldSpec<T, D> {
    return new SchemaFieldSpec({ target: value });
  }

  static schema<TFields extends RefFieldMap>(
    value: SchemaRef<TFields>,
  ): SchemaFieldSpec<InferRefFields<TFields>, "complex"> {
    return new SchemaFieldSpec({
      target: value as unknown as SchemaRef<RefFieldMap>,
    });
  }

  static lazySchema<TFields extends RefFieldMap>(
    value: () => SchemaRef<TFields>,
  ): SchemaFieldSpec<InferRefFields<TFields>, "complex"> {
    return new SchemaFieldSpec({
      lazySchema: value as unknown as () => SchemaRef<RefFieldMap>,
    });
  }

  static intrinsic(
    value: DirectValueTarget,
  ): SchemaFieldSpec<unknown, "complex"> {
    return new SchemaFieldSpec({ intrinsic: value });
  }

  static parameter(value: TypeParameter): SchemaFieldSpec<unknown, "complex"> {
    return new SchemaFieldSpec({ parameter: value });
  }

  required(): SchemaFieldSpec<
    Exclude<T, undefined>,
    D,
    false,
    N,
    A,
    M,
    Q,
    S,
    R
  > {
    this._optional = false;
    return this as unknown as SchemaFieldSpec<
      Exclude<T, undefined>,
      D,
      false,
      N,
      A,
      M,
      Q,
      S,
      R
    >;
  }

  optional(): SchemaFieldSpec<T | undefined, D, true, N, A, M, Q, S, R> {
    this._optional = true;
    return this as unknown as SchemaFieldSpec<
      T | undefined,
      D,
      true,
      N,
      A,
      M,
      Q,
      S,
      R
    >;
  }

  /** Optional and nullable at once: the common shape of an optional reference or window end. */
  maybe(): SchemaFieldSpec<T | undefined | null, D, true, true, A, M, Q, S, R> {
    this._optional = true;
    this._nullable = true;
    return this as unknown as SchemaFieldSpec<
      T | undefined | null,
      D,
      true,
      true,
      A,
      M,
      Q,
      S,
      R
    >;
  }

  nullable(): SchemaFieldSpec<T | null, D, O, true, A, M, Q, S, R> {
    this._nullable = true;
    return this as unknown as SchemaFieldSpec<
      T | null,
      D,
      O,
      true,
      A,
      M,
      Q,
      S,
      R
    >;
  }

  array(
    length?: LengthConstraintInput,
  ): SchemaFieldSpec<readonly T[], D, O, N, true, M, Q, S, R> {
    this._array = length === undefined ? {} : arrayBounds(length);
    return this as unknown as SchemaFieldSpec<
      readonly T[],
      D,
      O,
      N,
      true,
      M,
      Q,
      S,
      R
    >;
  }

  default(value: T | CanonicalValue | ExpressionRef<T>): this {
    this._default =
      value instanceof ExpressionRef ? value.ref() : (value as CanonicalValue);
    return this;
  }

  system(): SchemaFieldSpec<T, D, O, N, A, "system", Q, S, R> {
    this._mutation = "system";
    return this as unknown as SchemaFieldSpec<T, D, O, N, A, "system", Q, S, R>;
  }

  /** Set from the request context (signed-in user, app); clients never write it. */
  context(): SchemaFieldSpec<T, D, O, N, A, "context", Q, S, R> {
    this._mutation = "context";
    return this as unknown as SchemaFieldSpec<
      T,
      D,
      O,
      N,
      A,
      "context",
      Q,
      S,
      R
    >;
  }

  /** Changed only by state transitions (status, counters, timestamps). */
  transition(): SchemaFieldSpec<T, D, O, N, A, "transition", Q, S, R> {
    this._mutation = "transition";
    return this as unknown as SchemaFieldSpec<
      T,
      D,
      O,
      N,
      A,
      "transition",
      Q,
      S,
      R
    >;
  }

  createOnly(): SchemaFieldSpec<T, D, O, N, A, "create-only", Q, S, R> {
    this._mutation = "create-only";
    return this as unknown as SchemaFieldSpec<
      T,
      D,
      O,
      N,
      A,
      "create-only",
      Q,
      S,
      R
    >;
  }

  query(
    value: FieldQueryOptions<D, O, N, A>,
  ): QueriedField<SchemaFieldSpec<T, D, O, N, A, M, true, S, R>> {
    let filter: readonly QueryOperatorState[] | "*" | undefined;
    if (value.filter !== undefined) {
      filter =
        value.filter === "*"
          ? "*"
          : ([...value.filter] as QueryOperatorState[]);
      if (filter !== "*" && new Set(filter).size !== filter.length) {
        throw new TypeError("query filter operators must be unique");
      }
    }
    const sort = value.sort === true ? true : undefined;
    const search = value.search === true ? true : undefined;
    const allowNested = value.allowNested === true ? true : undefined;
    const select = value.select;
    if (
      select !== undefined &&
      !["default", "optional", "never"].includes(select)
    ) {
      throw new TypeError("query select must be default, optional or never");
    }
    if (
      filter === undefined &&
      sort === undefined &&
      search === undefined &&
      allowNested === undefined &&
      select === undefined
    ) {
      throw new TypeError("query requires at least one enabled capability");
    }
    this._query = {
      ...(filter === undefined ? {} : { filter }),
      ...(sort === undefined ? {} : { sort }),
      ...(search === undefined ? {} : { search }),
      ...(allowNested === undefined ? {} : { allowNested }),
      ...(select === undefined ? {} : { select }),
    };
    return this as unknown as QueriedField<
      SchemaFieldSpec<T, D, O, N, A, M, true, S, R>
    >;
  }

  /** The name this field had before, so that storage keeps its data. */
  renamedFrom(value: string): this {
    if (!value.trim()) throw new TypeError("previous field name is required");
    this._renamedFrom = value;
    return this;
  }

  /** Record the field this one repeats, so a form can be prefilled from it. */
  copiedFrom(source: SchemaFieldRef): this {
    this._copiedFrom = source;
    return this;
  }

  sensitive(): SchemaFieldSpec<T, D, O, N, A, M, Q, true, R> {
    this._sensitive = true;
    return this as unknown as SchemaFieldSpec<T, D, O, N, A, M, Q, true, R>;
  }

  policy(value: {
    readonly read?: PolicyRef;
    readonly write?: PolicyRef;
  }): this {
    if (value.read === undefined && value.write === undefined) {
      throw new TypeError("field policy requires read or write");
    }
    this._policy = {
      ...(value.read === undefined ? {} : { read: value.read.ref() }),
      ...(value.write === undefined ? {} : { write: value.write.ref() }),
    };
    return this;
  }

  description(value: string): this {
    this._description = requireText(value, "field description");
    return this;
  }

  relation(value: FieldRelationInput): this {
    this._relation = (owner) => ({
      target: resolveSchemaFieldReference(value.target, owner).toState(),
      cardinality: value.cardinality,
      ...(value.description === undefined
        ? {}
        : { description: value.description }),
      ...(value.enforcement === undefined
        ? {}
        : { enforcement: value.enforcement }),
      ...(value.resolver === undefined
        ? {}
        : {
            resolver: {
              application: value.resolver.application.ref(),
              operation: value.resolver.operation.ref(),
            },
          }),
      ...(value.onDelete === undefined ? {} : { onDelete: value.onDelete }),
      ...(value.onUpdate === undefined ? {} : { onUpdate: value.onUpdate }),
    });
    return this;
  }

  /**
   * Mark this field as a relation to something that does not exist yet (another contract or
   * database composition). It stays a plain typed value with no foreign key; validation fails once
   * the target exists so the relation is not forgotten.
   */
  deferredRelation(value: {
    readonly to: string;
    readonly reason: string;
  }): this {
    this._deferredRelation = {
      target: requireText(value.to, "deferred relation target"),
      reason: requireText(value.reason, "deferred relation reason"),
    };
    return this;
  }

  related(
    value: RelatedFieldInput,
  ): SchemaFieldSpec<T, D, O, N, A, M, Q, S, true> {
    this._related = (owner) => ({
      via: resolveSchemaFieldReference(value.via, owner).toState(),
      ...(value.inverse === undefined
        ? {}
        : {
            inverse: resolveSchemaFieldReference(
              value.inverse,
              owner,
            ).toState(),
          }),
      ...(value.cardinality === undefined
        ? {}
        : { cardinality: value.cardinality }),
    });
    return this as unknown as SchemaFieldSpec<T, D, O, N, A, M, Q, S, true>;
  }

  sources(values: Readonly<Record<string, FieldSourceDeclaration>>): this {
    if (Object.keys(values).length === 0) {
      throw new TypeError("field sources must not be empty");
    }
    this._sources = { ...values };
    return this;
  }

  tags(...values: readonly string[]): this {
    if (values.length === 0) {
      throw new TypeError("field tags requires at least one tag");
    }
    const normalized = values.map((value) => requireText(value, "field tag"));
    if (new Set(normalized).size !== normalized.length) {
      throw new TypeError("field tags must be unique");
    }
    this._tags = [...normalized].sort();
    return this;
  }

  explain(kind: ExplanationKindState, text: string): this {
    this._explanations.push({
      kind,
      text: requireText(text, "field explanation"),
    });
    return this;
  }

  isOptional(): boolean {
    return this._optional;
  }

  /** A stored value computed from other columns by the database. */
  generated(value: ExpressionRef<T>): this {
    this._generated = value.ref();
    return this;
  }

  private targetState(): SchemaFieldState["target"] {
    if (this.#target !== undefined) return this.#target.ref();
    if (this.#lazySchema !== undefined) return this.#lazySchema().ref();
    if (this.#intrinsic !== undefined) return this.#intrinsic.toState();
    throw new TypeError(
      "generic parameter fields are only valid inside generic property bodies",
    );
  }

  private semanticMetadata(): {
    readonly tags?: readonly string[];
    readonly explanations?: readonly ExplanationState[];
  } {
    return {
      ...(this._tags.length === 0 ? {} : { tags: [...this._tags] }),
      ...(this._explanations.length === 0
        ? {}
        : {
            explanations: this._explanations.map((value) => ({ ...value })),
          }),
    };
  }

  toState(owner?: DeclarationRef<"schema">): SchemaFieldState {
    if (this._relation !== undefined && this._related !== undefined) {
      throw new TypeError("a field cannot define both relation and related");
    }
    return {
      target: this.targetState(),
      ...(this._optional ? { optional: true } : {}),
      ...(this._nullable ? { nullable: true } : {}),
      ...(this._array === undefined ? {} : { array: { ...this._array } }),
      ...(this._description === undefined
        ? {}
        : { description: this._description }),
      ...(this._renamedFrom === undefined
        ? {}
        : { renamedFrom: this._renamedFrom }),
      ...(this._copiedFrom === undefined
        ? {}
        : { copiedFrom: this._copiedFrom.toState() }),
      ...(this._default === undefined ? {} : { default: this._default }),
      ...(this._generated === undefined ? {} : { generated: this._generated }),
      ...(this._mutation === undefined ? {} : { mutation: this._mutation }),
      ...(this._query === undefined ? {} : { query: { ...this._query } }),
      ...(this._sensitive ? { sensitive: true } : {}),
      ...(this._policy === undefined ? {} : { policy: { ...this._policy } }),
      ...(this._relation === undefined
        ? {}
        : { relation: this._relation(owner) }),
      ...(this._deferredRelation === undefined
        ? {}
        : { deferredRelation: { ...this._deferredRelation } }),
      ...(this._related === undefined ? {} : { related: this._related(owner) }),
      ...(this._sources === undefined
        ? {}
        : {
            sources: Object.fromEntries(
              Object.entries(this._sources)
                .sort(([a], [b]) => a.localeCompare(b))
                .map(([name, source]) => [name, source.toState()]),
            ),
          }),
      ...this.semanticMetadata(),
    };
  }

  toCompositeState(): CompositeFieldState {
    if (this._description !== undefined)
      throw new TypeError("field descriptions require a schema field");
    if (this.#parameter !== undefined) {
      throw new TypeError(
        "generic parameter fields cannot be materialized as standalone composite properties",
      );
    }
    if (
      this._generated !== undefined ||
      this._renamedFrom !== undefined ||
      this._copiedFrom !== undefined ||
      this._default !== undefined ||
      this._mutation !== undefined ||
      this._query !== undefined ||
      this._sensitive ||
      this._policy !== undefined ||
      this._relation !== undefined ||
      this._related !== undefined ||
      this._sources !== undefined
    ) {
      throw new TypeError(
        "composite fields may only define shape usage and semantic metadata",
      );
    }
    return {
      target: this.targetState(),
      ...(this._optional ? { optional: true } : {}),
      ...(this._nullable ? { nullable: true } : {}),
      ...(this._array === undefined ? {} : { array: { ...this._array } }),
      ...this.semanticMetadata(),
    };
  }

  toInlineTypeState(): TypeExpressionState {
    if (this.#intrinsic !== undefined || this.#lazySchema !== undefined) {
      throw new TypeError(
        "intrinsic and lazy schema targets cannot appear inside recursive type expressions",
      );
    }
    let type: TypeExpressionState;
    if (this.#parameter !== undefined) {
      type = { kind: "parameter", parameter: this.#parameter.toState() };
    } else {
      type = {
        kind: "reference",
        target: requirePresent(this.#target, "schema field target").ref(),
      };
    }
    if (this._array !== undefined) {
      type = {
        kind: "array",
        items: type,
        ...(Object.keys(this._array).length === 0
          ? {}
          : { length: { ...this._array } }),
      };
    }
    if (this._nullable) type = { kind: "nullable", value: type };
    return type;
  }
}

export type InferSchemaField<T> = T extends {
  readonly __value?: infer V;
}
  ? V
  : never;

export type InferSchemaFields<T extends SchemaFieldMap> = {
  readonly [K in keyof T]: InferSchemaField<T[K]>;
};

export function field<
  K extends PropertyDeclarationKind,
  T,
  D extends QueryDomain,
>(value: PropertyRef<K, T, D>): SchemaFieldSpec<T, D>;
export function field<TFields extends RefFieldMap>(
  value: SchemaRef<TFields>,
): SchemaFieldSpec<InferRefFields<TFields>, "complex">;
export function field<TFields extends RefFieldMap>(
  value: () => SchemaRef<TFields>,
): SchemaFieldSpec<InferRefFields<TFields>, "complex">;
export function field(
  value: DirectValueTarget,
): SchemaFieldSpec<unknown, "complex">;
export function field(
  value: TypeParameter,
): SchemaFieldSpec<unknown, "complex">;
export function field(
  value:
    | PropertyRef<PropertyDeclarationKind, unknown, QueryDomain>
    | SchemaRef<RefFieldMap>
    | (() => SchemaRef<RefFieldMap>)
    | DirectValueTarget
    | TypeParameter,
): SchemaFieldSpec<unknown, QueryDomain> {
  if (typeof value === "function") return SchemaFieldSpec.lazySchema(value);
  if (
    value instanceof IntrinsicValueTarget ||
    value instanceof GeometryTarget
  ) {
    return SchemaFieldSpec.intrinsic(value);
  }
  if (!("ref" in value)) return SchemaFieldSpec.parameter(value);
  if (value.kind === "schema") return SchemaFieldSpec.schema(value);
  return SchemaFieldSpec.property(value);
}

export function fieldUse<
  K extends PropertyDeclarationKind,
  T,
  D extends QueryDomain,
>(value: PropertyRef<K, T, D>): SchemaFieldSpec<T, D> {
  return field(value);
}
