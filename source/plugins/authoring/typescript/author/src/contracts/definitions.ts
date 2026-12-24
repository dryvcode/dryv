import type {
  CanonicalScalar,
  CanonicalValue,
  DeclarationRef,
  DefinitionMetadataState,
  LengthConstraintState,
  OperationPortRefState,
  PropertyDeclarationKind,
  SchemaRoleState,
  SemanticMetadataState,
  TypeExpressionState,
  TypeParameterState,
  ValueTargetState,
} from "#/contracts/foundation";

export interface RangeConstraintState {
  readonly min?: number;
  readonly max?: number;
}

export interface PatternConstraintState {
  readonly match?: readonly string[];
  readonly starts?: readonly string[];
  readonly ends?: readonly string[];
  readonly allow?: readonly string[];
  readonly deny?: readonly string[];
}

/** Static authoring components normalized by the TypeScript compiler. */
export interface TemporalValueState {
  readonly timeZone?: string;
  readonly year?: number;
  readonly month?: number;
  readonly day?: number;
  readonly hour?: number;
  readonly minute?: number;
  readonly second?: number;
  readonly millisecond?: number;
  readonly microsecond?: number;
}

export interface TemporalDurationState {
  readonly years?: number;
  readonly months?: number;
  readonly days?: number;
  readonly hours?: number;
  readonly minutes?: number;
  readonly seconds?: number;
  readonly milliseconds?: number;
}

export type TemporalBoundState =
  | string
  | TemporalValueState
  | TemporalDurationState
  | DeclarationRef<"expression">;

export interface TemporalRangeState {
  readonly min?: TemporalBoundState;
  readonly max?: TemporalBoundState;
}

export type TemporalDirectionRuleState = true | TemporalDurationState;

export type StringKindState = "text" | "format";

/** The canonical string formats. Other shapes are text with a pattern. */
export const STRING_FORMATS = [
  "uuid",
  "ulid",
  "email",
  "url",
  "uri",
  "hostname",
  "ip",
  "ipv4",
  "ipv6",
  "phone",
  "e164",
  "slug",
  "hex-color",
  "base64",
  "hex",
  "jwt",
  "semver",
  "mime-type",
  "locale",
  "language-tag",
  "country-code",
  "currency-code",
  "path",
  "file-path",
  "file-name",
  "regex",
  "html",
  "markdown",
  "json",
  "yaml",
  "xml",
  "csv",
] as const;
export type StringFormatState = (typeof STRING_FORMATS)[number];
export type NumberKindState =
  | "number"
  | "integer"
  | "decimal"
  | "float"
  | "double";
export type TemporalKindState =
  | "date"
  | "time"
  | "date-time"
  | "instant"
  | "zoned-date-time"
  | "duration"
  | "interval"
  | "year-month"
  | "month-day";
export type TemporalPrecisionState = "second" | "millisecond" | "microsecond";

export interface PropertyDeprecationState {
  readonly since: string;
  readonly reason: string;
  readonly replacedBy?: DeclarationRef<PropertyDeclarationKind>;
}

export interface PropertyDefinitionMetadataState
  extends DefinitionMetadataState,
    SemanticMetadataState {
  readonly deprecated?: PropertyDeprecationState;
  readonly removed: boolean;
}

export interface StringPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "primitive";
  readonly type: "string";
  readonly primitiveKind: StringKindState;
  readonly format?: StringFormatState;
  readonly length?: LengthConstraintState;
  readonly pattern?: PatternConstraintState;
}

export interface NumberPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "primitive";
  readonly type: "number";
  readonly primitiveKind: NumberKindState;
  readonly format?: string;
  readonly range?: RangeConstraintState;
  readonly multipleOf?: number;
  readonly bits?: number;
  readonly unsigned?: boolean;
  readonly precision?: number;
  readonly scale?: number;
  readonly currency?: string;
  readonly minorUnits?: true;
}

export interface BooleanPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "primitive";
  readonly type: "boolean";
}

export interface FilePropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "primitive";
  readonly type: "file";
  readonly mediaTypes: readonly string[];
  readonly maxBytes?: number;
}

export interface JsonPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "primitive";
  readonly type: "json";
  readonly document?: DeclarationRef<"schema">;
}

export type PrimitivePropertyState =
  | JsonPropertyState
  | FilePropertyState
  | StringPropertyState
  | NumberPropertyState
  | BooleanPropertyState;

export interface TemporalPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "temporal";
  readonly temporalKind: TemporalKindState;
  readonly precision?: TemporalPrecisionState;
  readonly point?: DeclarationRef<"temporal">;
  readonly range?: TemporalRangeState;
  readonly past?: TemporalDirectionRuleState;
  readonly future?: TemporalDirectionRuleState;
  readonly timeZone?: string;
}

export interface EnumMemberState {
  readonly value: CanonicalScalar;
  readonly title?: string;
  readonly description?: string;
}

export interface EnumPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "enum";
  readonly values: Readonly<Record<string, EnumMemberState>>;
  readonly ordered: boolean;
}

export interface CompositeFieldState extends SemanticMetadataState {
  readonly target: ValueTargetState;
  readonly optional?: true;
  readonly nullable?: true;
  readonly array?: { readonly min?: number; readonly max?: number };
}

export interface CompositePropertyState
  extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "composite";
  readonly fields: Readonly<Record<string, CompositeFieldState>>;
  readonly invariants: readonly DeclarationRef<"expression">[];
}

export interface LiteralPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "literal";
  readonly value: CanonicalScalar | null;
}

export interface UnionPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "union";
  readonly discriminant: string;
  readonly representation?: "internal" | "adjacent";
  readonly members: Readonly<Record<string, TypeExpressionState>>;
}

export interface RecordPropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "record";
  readonly keys: TypeExpressionState;
  readonly values: TypeExpressionState;
}

export interface TuplePropertyState extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "tuple";
  readonly items: readonly TypeExpressionState[];
}

export interface GenericDefinitionPropertyState
  extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "generic";
  readonly genericKind: "definition";
  readonly parameters: readonly TypeParameterState[];
  readonly value: TypeExpressionState;
}

export interface GenericApplicationPropertyState
  extends PropertyDefinitionMetadataState {
  readonly identity: symbol;
  readonly kind: "generic";
  readonly genericKind: "application";
  readonly target: DeclarationRef<"generic">;
  readonly arguments: readonly TypeExpressionState[];
}

export type GenericPropertyState =
  | GenericDefinitionPropertyState
  | GenericApplicationPropertyState;

export interface SchemaFieldRefState {
  readonly schema: DeclarationRef<"schema">;
  readonly field: string;
}

/** Absent means editable. context: set from the request context. transition: changed only by state transitions. */
export type FieldMutationState = "fixed" | "system" | "context" | "transition";
/** default: selected unless narrowed. optional: selectable on request. never: never selectable. */
export type FieldSelectState = "default" | "optional" | "never";

export type QueryOperatorState =
  | "equal"
  | "notEqual"
  | "in"
  | "notIn"
  | "contains"
  | "startsWith"
  | "endsWith"
  | "greaterThan"
  | "greaterThanOrEqual"
  | "lessThan"
  | "lessThanOrEqual"
  | "between"
  | "before"
  | "after"
  | "isNull"
  | "isNotNull"
  | "exists"
  | "notExists"
  | "containsAny"
  | "containsAll"
  | "isEmpty"
  | "isNotEmpty";

export interface FieldFindState {
  readonly filter?: readonly QueryOperatorState[] | "*";
  readonly sort?: true;
  readonly search?: true;
  readonly allowNested?: true;
  readonly select?: FieldSelectState;
}

export interface FieldPolicyState {
  readonly read?: DeclarationRef<"policy">;
  readonly write?: DeclarationRef<"policy">;
}

export type RelationCardinalityState =
  | "one-to-one"
  | "one-to-many"
  | "many-to-one"
  | "many-to-many";

export type RelationLifecycleState =
  | "restrict"
  | "cascade"
  | "detach"
  | "reset";

export interface FieldRelationState {
  readonly description?: string;
  readonly enforcement?: "foreign-key" | "reference";
  readonly resolver?: {
    readonly application: DeclarationRef<"application">;
    readonly operation: DeclarationRef<"operation">;
  };
  readonly target: SchemaFieldRefState;
  readonly cardinality: RelationCardinalityState;
  readonly onDelete?: RelationLifecycleState;
  readonly onUpdate?: RelationLifecycleState;
}

export interface RelatedFieldState {
  readonly via: SchemaFieldRefState;
  readonly inverse?: SchemaFieldRefState;
  readonly cardinality?: RelationCardinalityState;
}

export type FieldSourceInputState =
  | { readonly kind: "value" }
  | { readonly kind: "field"; readonly value: SchemaFieldRefState };

export type FieldSourcePurposeState = "value" | "resolve" | "options";

export interface FieldSourceBindingState {
  readonly target: OperationPortRefState;
  readonly source: FieldSourceInputState;
}

export interface FieldSourceState {
  readonly purpose: FieldSourcePurposeState;
  readonly output: OperationPortRefState;
  readonly inputs?: readonly FieldSourceBindingState[];
}

export interface ProjectionFieldState {
  readonly from: string;
  readonly optional?: boolean;
  readonly nullable?: boolean;
  readonly array?: { readonly min?: number; readonly max?: number } | false;
}

export interface ProjectionUsageState {
  readonly optional?: boolean;
  readonly nullable?: boolean;
  readonly array?: { readonly min?: number; readonly max?: number } | false;
}

export interface ProjectionSelectionState {
  readonly pick?: readonly string[];
  readonly omit?: readonly string[];
  readonly rename?: Readonly<Record<string, string>>;
  readonly usage?: Readonly<Record<string, ProjectionUsageState>>;
}

export type ProjectionPurposeState =
  | "read"
  | "create"
  | "edit"
  | "find"
  | "custom";

/** Author-only selectors; compiler expands these to canonical projection fields. */
export interface ProjectionState {
  readonly source: DeclarationRef<"schema">;
  readonly purpose: ProjectionPurposeState;
  readonly policies?: readonly DeclarationRef<"policy">[];
  readonly selection: ProjectionSelectionState;
}

export type IndexMethod = "btree" | "gist" | "gin" | "brin" | "hash";

export interface SchemaStorageIndexState {
  readonly nullsNotDistinct?: true;
  readonly description?: string;
  readonly fields: readonly string[];
  readonly name?: string;
  readonly unique: boolean;
  readonly method?: IndexMethod;
  readonly where?: DeclarationRef<"expression">;
  readonly operatorClass?: string;
  readonly textSearch?: string;
}

/**
 * Named storage rules beyond columns and indexes:
 * - `no-overlap`: rows with equal `scope` values must not have overlapping half-open windows [start, end);
 * - `acyclic`: following the self-referencing `field` never returns to the starting row;
 * - `same-as`: where the self-referencing `field` is set, the referenced row has equal `match` values;
 * - `references`: the tuple `fields` must match an existing row of `target` on `targetFields` (a composite
 *   foreign key, for relations that must also agree on an owner).
 */
export type SchemaStorageConstraintState =
  | {
      readonly name: string;
      readonly description?: string;
      readonly kind: "no-overlap";
      readonly scope: readonly string[];
      readonly start: string;
      readonly end: string;
      readonly where?: DeclarationRef<"expression">;
    }
  | {
      readonly name: string;
      readonly description?: string;
      readonly kind: "acyclic";
      readonly field: string;
    }
  | {
      readonly name: string;
      readonly description?: string;
      readonly kind: "same-as";
      readonly field: string;
      readonly match: readonly string[];
    }
  | {
      readonly name: string;
      readonly description?: string;
      readonly kind: "references";
      readonly fields: readonly string[];
      readonly target: DeclarationRef<"schema">;
      readonly targetFields: readonly string[];
    };

export type StorageKindState = "persistent" | "volatile";

export type PartitionScalarState = string | number | boolean | null;
export type PartitionBoundState =
  | { readonly kind: "list"; readonly values: readonly PartitionScalarState[] }
  | {
      readonly kind: "range";
      readonly lower?: readonly PartitionScalarState[] | null;
      readonly upper?: readonly PartitionScalarState[] | null;
    }
  | {
      readonly kind: "hash";
      readonly modulus: number;
      readonly remainder: number;
    }
  | { readonly kind: "default" };
export interface RangePartitionSeriesState {
  readonly start: string;
  readonly end: string;
  readonly unit: "day" | "month" | "year";
  readonly step?: number;
  readonly name: string;
}
export interface StoragePartitionState {
  readonly name: string;
  readonly bound: PartitionBoundState;
  readonly partitioning?: StoragePartitioningState;
}
export interface StoragePartitioningState {
  readonly strategy: "list" | "range" | "hash";
  readonly keys: readonly string[];
  readonly partitions: readonly StoragePartitionState[];
  readonly series?: RangePartitionSeriesState;
}

export interface ChangeBindingState {
  readonly source: "current" | "previous" | "change-id";
  readonly path?: readonly string[];
}
export interface StorageHookState {
  readonly name: string;
  readonly event: "insert" | "update" | "delete";
  readonly timing: "before" | "after" | "after-commit";
  readonly coverage: "managed-writes" | "all-writes";
  readonly operation: DeclarationRef<"operation">;
  readonly inputs: Readonly<Record<string, ChangeBindingState>>;
}
export interface SchemaStorageFacetState {
  readonly hooks?: readonly StorageHookState[];
  readonly partitioning?: StoragePartitioningState;
  readonly store?: string;
  readonly name?: string;
  readonly renamedFrom?: string;
  readonly namespace?: string;
  readonly kind: StorageKindState;
  readonly primaryKey?: readonly string[];
  readonly indexes?: readonly SchemaStorageIndexState[];
  readonly constraints?: readonly SchemaStorageConstraintState[];
}

export interface SchemaFacetsState {
  readonly storage?: SchemaStorageFacetState;
}

/** A relation to a target that is not authored or composed yet; carries no foreign key. */
export interface DeferredRelationState {
  /** `<schema registry name>.<field>` of the future target. */
  readonly target: string;
  readonly reason: string;
}

export interface SchemaFieldState extends SemanticMetadataState {
  readonly description?: string;
  /** The name this field had before, so that storage keeps its data. */
  readonly renamedFrom?: string;
  /** The field this one was copied from. */
  readonly copiedFrom?: SchemaFieldRefState;
  readonly generated?: DeclarationRef<"expression">;
  readonly target: ValueTargetState;
  readonly optional?: true;
  readonly nullable?: true;
  readonly array?: { readonly min?: number; readonly max?: number };
  readonly default?: CanonicalValue | DeclarationRef<"expression">;
  readonly mutation?: FieldMutationState;
  readonly find?: FieldFindState;
  readonly sensitive?: true;
  readonly policy?: FieldPolicyState;
  readonly relation?: FieldRelationState;
  readonly deferredRelation?: DeferredRelationState;
  readonly related?: RelatedFieldState;
  readonly sources?: Readonly<Record<string, FieldSourceState>>;
}

export interface SchemaInvariantState {
  readonly description?: string;
  readonly name: string;
  readonly rule: DeclarationRef<"expression">;
  readonly message?: string;
}

export interface StorageViewState {
  readonly lifecycle?: "migrations" | "objects";
  readonly query: DeclarationRef<"query">;
  readonly namespace?: string;
  readonly materialized?: true;
}

export interface SchemaState
  extends DefinitionMetadataState,
    SemanticMetadataState {
  readonly identity: symbol;
  readonly kind: "schema";
  readonly unknownProperties?: "reject" | "strip" | "keep";
  readonly role?: SchemaRoleState;
  readonly abstract?: true;
  readonly extends?: DeclarationRef<"schema">;
  readonly owner?: readonly {
    readonly field: string;
    readonly policy?: DeclarationRef<"policy">;
    readonly name?: string;
  }[];
  readonly unique?: readonly {
    readonly fields: readonly string[];
    readonly failure: DeclarationRef<"failure">;
    readonly when?: DeclarationRef<"expression">;
  }[];
  readonly softDelete?: string;
  readonly projection?: ProjectionState;
  readonly views?: Readonly<Record<string, StorageViewState>>;
  readonly fromQuery?: {
    readonly query: DeclarationRef<"query">;
    readonly selectionPath: readonly string[];
  };
  readonly fields: Readonly<Record<string, SchemaFieldState>>;
  readonly facets?: SchemaFacetsState;
  readonly invariants?: readonly SchemaInvariantState[];
}
