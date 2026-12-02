import type {
  ProjectionPurposeState,
  ProjectionState,
  ProjectionUsageState,
  QueryDomain,
} from "#/contracts/index";
import type { SchemaFieldLike } from "#/definitions/schemas/field";
import { requireText } from "#/foundation/metadata";
import type {
  InferRefFieldMeta,
  PolicyRef,
  RefFieldLike,
  RefFieldMap,
  RefFieldMeta,
  SchemaRef,
} from "#/foundation/ref";

export interface ProjectionUsageInput {
  readonly optional?: boolean;
  readonly nullable?: boolean;
  readonly array?:
    | false
    | {
        readonly min?: number;
        readonly max?: number;
      };
}

interface ProjectionEntry<
  S extends string = string,
  F extends RefFieldLike = RefFieldLike,
> {
  readonly source: S;
  readonly field: F;
}

export type ProjectionSelectionMap = Readonly<
  Record<string, ProjectionEntry<string, RefFieldLike>>
>;

type InitialSelection<TFields extends RefFieldMap> = {
  readonly [K in Extract<keyof TFields, string>]: ProjectionEntry<
    K,
    TFields[K]
  >;
};

type EntryField<T> = T extends ProjectionEntry<string, infer F> ? F : never;
type EntryMeta<T> = InferRefFieldMeta<EntryField<T>>;

type EligibleForPurpose<
  T,
  P extends ProjectionPurposeState,
> = P extends "custom"
  ? true
  : EntryMeta<T> extends infer M
    ? M extends {
        readonly mutation: infer Mutation;
        readonly query: infer Query;
        readonly sensitive: infer Sensitive;
        readonly related: infer Related;
      }
      ? Sensitive extends true
        ? false
        : P extends "read"
          ? true
          : P extends "create"
            ? Related extends true
              ? false
              : Mutation extends "system" | "context" | "transition"
                ? false
                : true
            : P extends "edit"
              ? Related extends true
                ? false
                : Mutation extends
                      | "system"
                      | "create-only"
                      | "context"
                      | "transition"
                  ? false
                  : true
              : P extends "query"
                ? Query extends false
                  ? false
                  : true
                : true
      : true
    : true;

type PurposeSelection<
  TSelection extends ProjectionSelectionMap,
  P extends ProjectionPurposeState,
> = {
  readonly [K in keyof TSelection as EligibleForPurpose<
    TSelection[K],
    P
  > extends true
    ? K
    : never]: TSelection[K];
};

type RenameSelection<
  TSelection extends ProjectionSelectionMap,
  TMap extends Partial<Record<Extract<keyof TSelection, string>, string>>,
> = {
  readonly [K in Extract<keyof TSelection, string> as K extends keyof TMap
    ? TMap[K] extends string
      ? TMap[K]
      : K
    : K]: TSelection[K];
};

type FieldValue<F> = F extends { readonly __value?: infer V } ? V : never;
type FieldMeta<F> = InferRefFieldMeta<F>;
type NonNullish<T> = Exclude<T, null | undefined>;
type ScalarValue<F> = FieldMeta<F>["array"] extends true
  ? NonNullish<FieldValue<F>> extends readonly (infer I)[]
    ? I
    : NonNullish<FieldValue<F>>
  : NonNullish<FieldValue<F>>;

type UsageBoolean<
  U extends ProjectionUsageInput,
  K extends "optional" | "nullable",
  Fallback extends boolean,
> = K extends keyof U ? (U[K] extends true ? true : false) : Fallback;

type UsageArray<
  U extends ProjectionUsageInput,
  Fallback extends boolean,
> = "array" extends keyof U
  ? U["array"] extends false
    ? false
    : true
  : Fallback;

type ApplyUsageValue<
  F,
  U extends ProjectionUsageInput,
  M extends RefFieldMeta = FieldMeta<F>,
  A extends boolean = UsageArray<U, M["array"]>,
  N extends boolean = UsageBoolean<U, "nullable", M["nullable"]>,
  O extends boolean = UsageBoolean<U, "optional", M["optional"]>,
> =
  | (A extends true ? readonly ScalarValue<F>[] : ScalarValue<F>)
  | (N extends true ? null : never)
  | (O extends true ? undefined : never);

type ApplyUsageMeta<
  F,
  U extends ProjectionUsageInput,
  M extends RefFieldMeta = FieldMeta<F>,
> = {
  readonly queryDomain: M["queryDomain"];
  readonly optional: UsageBoolean<U, "optional", M["optional"]>;
  readonly nullable: UsageBoolean<U, "nullable", M["nullable"]>;
  readonly array: UsageArray<U, M["array"]>;
  readonly mutation: M["mutation"];
  readonly query: M["query"];
  readonly sensitive: M["sensitive"];
  readonly related: M["related"];
};

type ApplyUsageField<F, U extends ProjectionUsageInput> = SchemaFieldLike<
  ApplyUsageValue<F, U>,
  FieldMeta<F>["queryDomain"] extends QueryDomain
    ? FieldMeta<F>["queryDomain"]
    : QueryDomain,
  ApplyUsageMeta<F, U>
>;

type UsageSelection<
  TSelection extends ProjectionSelectionMap,
  TUsage extends Partial<
    Record<Extract<keyof TSelection, string>, ProjectionUsageInput>
  >,
> = {
  readonly [K in keyof TSelection]: TSelection[K] extends ProjectionEntry<
    infer S,
    infer F
  >
    ? ProjectionEntry<
        S,
        K extends keyof TUsage
          ? TUsage[K] extends ProjectionUsageInput
            ? ApplyUsageField<F, TUsage[K]>
            : F
          : F
      >
    : never;
};

export type ProjectionOutputFields<TSelection extends ProjectionSelectionMap> =
  {
    readonly [K in keyof TSelection]: EntryField<TSelection[K]> extends infer F
      ? F extends SchemaFieldLike
        ? F
        : never
      : never;
  };

function normalizeUsage(value: ProjectionUsageInput): ProjectionUsageState {
  if (value.array !== undefined && value.array !== false) {
    const { min, max } = value.array;
    for (const [name, item] of [
      ["min", min],
      ["max", max],
    ] as const) {
      if (item !== undefined && (!Number.isInteger(item) || item < 0)) {
        throw new TypeError(
          `projection array ${name} must be a non-negative integer`,
        );
      }
    }
    if (min !== undefined && max !== undefined && min > max) {
      throw new TypeError("projection array min must not exceed max");
    }
  }
  return {
    ...(value.optional === undefined ? {} : { optional: value.optional }),
    ...(value.nullable === undefined ? {} : { nullable: value.nullable }),
    ...(value.array === undefined
      ? {}
      : {
          array: value.array === false ? false : { ...value.array },
        }),
  };
}

/**
 * Author-only projection selector. Pick/omit/rename/usage are intentionally
 * resolved by the compiler into Runtime IR's explicit projection.fields map.
 */
export class ProjectionDeclaration<
  TSourceFields extends RefFieldMap = RefFieldMap,
  TSelection extends ProjectionSelectionMap = InitialSelection<TSourceFields>,
> {
  declare readonly __outputFields?: ProjectionOutputFields<TSelection>;
  readonly #source: SchemaRef<TSourceFields>;
  private _purpose?: ProjectionPurposeState;
  private _policies: PolicyRef[] = [];
  private _pick?: string[];
  private _omit?: string[];
  private _rename: Record<string, string> = {};
  private _usage: Record<string, ProjectionUsageState> = {};

  constructor(source: SchemaRef<TSourceFields>) {
    this.#source = source;
  }

  private sourceField(name: string): string {
    for (const [source, output] of Object.entries(this._rename)) {
      if (output === name) return source;
    }
    return name;
  }

  purpose<P extends ProjectionPurposeState>(
    value: P,
  ): ProjectionDeclaration<TSourceFields, PurposeSelection<TSelection, P>> {
    this._purpose = value;
    return this as unknown as ProjectionDeclaration<
      TSourceFields,
      PurposeSelection<TSelection, P>
    >;
  }

  read(): ProjectionDeclaration<
    TSourceFields,
    PurposeSelection<TSelection, "read">
  > {
    return this.purpose("read");
  }

  create(): ProjectionDeclaration<
    TSourceFields,
    PurposeSelection<TSelection, "create">
  > {
    return this.purpose("create");
  }

  edit(): ProjectionDeclaration<
    TSourceFields,
    PurposeSelection<TSelection, "edit">
  > {
    return this.purpose("edit");
  }

  query(): ProjectionDeclaration<
    TSourceFields,
    PurposeSelection<TSelection, "query">
  > {
    return this.purpose("query");
  }

  custom(): ProjectionDeclaration<TSourceFields, TSelection> {
    return this.purpose("custom") as ProjectionDeclaration<
      TSourceFields,
      TSelection
    >;
  }

  policies(...values: readonly PolicyRef[]): this {
    this._policies = [...values];
    return this;
  }

  pick<const K extends Extract<keyof TSelection, string>>(
    ...fields: readonly K[]
  ): ProjectionDeclaration<TSourceFields, Pick<TSelection, K>> {
    if (this._omit !== undefined) {
      throw new TypeError("projection cannot combine pick and omit selectors");
    }
    if (fields.length === 0) {
      throw new TypeError("projection pick requires at least one field");
    }
    if (new Set(fields).size !== fields.length) {
      throw new TypeError("projection pick fields must be unique");
    }
    this._pick = fields.map((field) => this.sourceField(field));
    return this as unknown as ProjectionDeclaration<
      TSourceFields,
      Pick<TSelection, K>
    >;
  }

  omit<const K extends Extract<keyof TSelection, string>>(
    ...fields: readonly K[]
  ): ProjectionDeclaration<TSourceFields, Omit<TSelection, K>> {
    if (this._pick !== undefined) {
      throw new TypeError("projection cannot combine pick and omit selectors");
    }
    if (fields.length === 0) {
      throw new TypeError("projection omit requires at least one field");
    }
    if (new Set(fields).size !== fields.length) {
      throw new TypeError("projection omit fields must be unique");
    }
    this._omit = fields.map((field) => this.sourceField(field));
    return this as unknown as ProjectionDeclaration<
      TSourceFields,
      Omit<TSelection, K>
    >;
  }

  rename<
    const TMap extends Partial<
      Record<Extract<keyof TSelection, string>, string>
    >,
  >(
    values: TMap,
  ): ProjectionDeclaration<TSourceFields, RenameSelection<TSelection, TMap>> {
    const outputs = new Set<string>();
    for (const [current, output] of Object.entries(values).sort(([a], [b]) =>
      a.localeCompare(b),
    )) {
      if (output === undefined) continue;
      const name = requireText(output, "projection output field");
      if (outputs.has(name)) {
        throw new TypeError(`duplicate projection output field: ${name}`);
      }
      outputs.add(name);
      const source = this.sourceField(current);
      this._rename[source] = name;
    }
    return this as unknown as ProjectionDeclaration<
      TSourceFields,
      RenameSelection<TSelection, TMap>
    >;
  }

  usage<
    const TUsage extends Partial<
      Record<Extract<keyof TSelection, string>, ProjectionUsageInput>
    >,
  >(
    values: TUsage,
  ): ProjectionDeclaration<TSourceFields, UsageSelection<TSelection, TUsage>> {
    const mapped = { ...this._usage };
    for (const [field, usage] of Object.entries(values).sort(([a], [b]) =>
      a.localeCompare(b),
    )) {
      if (usage !== undefined) {
        mapped[this.sourceField(field)] = normalizeUsage(usage);
      }
    }
    this._usage = mapped;
    return this as unknown as ProjectionDeclaration<
      TSourceFields,
      UsageSelection<TSelection, TUsage>
    >;
  }

  toState(): ProjectionState {
    if (this._purpose === undefined) {
      throw new TypeError("projection purpose must be selected explicitly");
    }
    return {
      source: this.#source.ref(),
      purpose: this._purpose,
      ...(this._policies.length === 0
        ? {}
        : { policies: this._policies.map((value) => value.ref()) }),
      selection: {
        ...(this._pick === undefined ? {} : { pick: [...this._pick] }),
        ...(this._omit === undefined ? {} : { omit: [...this._omit] }),
        ...(Object.keys(this._rename).length === 0
          ? {}
          : { rename: { ...this._rename } }),
        ...(Object.keys(this._usage).length === 0
          ? {}
          : { usage: { ...this._usage } }),
      },
    };
  }
}

export function projection<TFields extends RefFieldMap>(
  source: SchemaRef<TFields>,
): ProjectionDeclaration<TFields> {
  return new ProjectionDeclaration(source);
}
