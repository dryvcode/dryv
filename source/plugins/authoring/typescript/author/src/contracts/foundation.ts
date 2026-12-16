export type CanonicalScalar = boolean | number | string;
export type CanonicalValue =
  | CanonicalScalar
  | null
  | readonly CanonicalValue[]
  | { readonly [key: string]: CanonicalValue };

export type PrimitiveTypeName = "string" | "number" | "boolean";
export type ExecutionMode = "sync" | "async";
export type PresenceState = "inherit" | "required" | "optional";
export type QueryDomain =
  | "string"
  | "number"
  | "temporal"
  | "scalar"
  | "complex";

export interface LengthConstraintState {
  readonly exact?: number;
  readonly min?: number;
  readonly max?: number;
}

export interface AuthorSourceLocation {
  readonly path: string;
  readonly line?: number;
  readonly column?: number;
}

export type NoteLabelState =
  | "summary"
  | "explanation"
  | "note"
  | "warning"
  | "important"
  | "advice"
  | "comment"
  | "example"
  | "security"
  | "usage"
  | "implementation";

export interface NoteState {
  readonly kind: NoteLabelState;
  readonly text: string;
}

export interface SemanticMetadataState {
  readonly tags?: readonly string[];
  readonly notes?: readonly NoteState[];
}

export type PropertyDeclarationKind =
  | "primitive"
  | "enum"
  | "composite"
  | "literal"
  | "union"
  | "record"
  | "tuple"
  | "generic"
  | "temporal";

export type DeclarationKind =
  | "group"
  | PropertyDeclarationKind
  | "schema"
  | "query"
  | "expression"
  | "policy"
  | "failure"
  | "event"
  | "operation"
  | "view"
  | "workflow"
  | "surface"
  | "theme"
  | "feature"
  | "application";

export interface DeclarationRef<K extends DeclarationKind = DeclarationKind> {
  readonly kind: K;
  readonly identity: symbol;
  /** Diagnostic only: the `group.Name` the declaration was registered under, when known. */
  readonly label?: string;
}

export type ValueTargetKind = PropertyDeclarationKind | "schema";
export type ValueTargetRef = DeclarationRef<ValueTargetKind>;
export type ValueRefState = ValueTargetRef;

export interface ValuePortState {
  readonly name?: string;
  readonly value: ValueRefState;
}

export type PortDirectionState = "input" | "output";

export interface OperationPortRefState {
  readonly operation: DeclarationRef<"operation">;
  readonly direction: PortDirectionState;
  /** An input field's name; omitted for the output or a whole schema input. */
  readonly field?: string;
  /** Nested schema field names below that value. */
  readonly path?: readonly string[];
}

export interface WorkflowPortRefState {
  readonly workflow: DeclarationRef<"workflow">;
  readonly direction: PortDirectionState;
  readonly index: number;
}

export interface WorkflowStepRefState {
  readonly workflow: DeclarationRef<"workflow">;
  readonly step: string;
}

export type IntrinsicValueTargetKind = "unknown" | "dynamic";
export type IntrinsicValueTargetState = {
  readonly kind: IntrinsicValueTargetKind;
};
export type GeometryShape =
  | "any"
  | "point"
  | "linestring"
  | "polygon"
  | "multipoint"
  | "multilinestring"
  | "multipolygon"
  | "geometrycollection";
export type GeometryDimensions = "xy" | "xyz" | "xym" | "xyzm";
export interface GeometrySpec {
  readonly shape: GeometryShape;
  readonly srid: number;
  readonly dimensions?: GeometryDimensions;
  /** Store as a geography (distances and areas on the ellipsoid). */
  readonly geography?: true;
}
export interface GeometryTargetState {
  readonly kind: "geometry";
  readonly geometry: GeometrySpec;
}
export type ValueTargetState =
  | ValueTargetRef
  | IntrinsicValueTargetState
  | GeometryTargetState;

export interface TypeParameterState {
  readonly name: string;
  readonly description?: string;
}

export type TypeExpressionState =
  | { readonly kind: "primitive"; readonly name: PrimitiveTypeName }
  | { readonly kind: "reference"; readonly target: ValueTargetRef }
  | { readonly kind: "literal"; readonly value: CanonicalScalar | null }
  | {
      readonly kind: "array";
      readonly items: TypeExpressionState;
      readonly length?: LengthConstraintState;
    }
  | { readonly kind: "tuple"; readonly items: readonly TypeExpressionState[] }
  | {
      readonly kind: "record";
      readonly keys: TypeExpressionState;
      readonly values: TypeExpressionState;
    }
  | {
      readonly kind: "object";
      readonly fields: Readonly<Record<string, TypeExpressionState>>;
      readonly required: readonly string[];
    }
  | { readonly kind: "union"; readonly members: readonly TypeExpressionState[] }
  | { readonly kind: "parameter"; readonly parameter: TypeParameterState }
  | {
      readonly kind: "generic";
      readonly target: DeclarationRef<"generic">;
      readonly arguments: readonly TypeExpressionState[];
    }
  | { readonly kind: "nullable"; readonly value: TypeExpressionState };

export interface ValueSpecState {
  readonly type: TypeExpressionState;
  readonly presence: PresenceState;
  readonly default?: CanonicalValue;
}

export interface HttpScopeState {
  readonly root: string;
}

export interface StorageScopeState {
  readonly store?: string;
  readonly namespace?: string;
}

export interface ScopeFacetsState {
  readonly http?: HttpScopeState;
  readonly storage?: StorageScopeState;
}

export interface GroupState extends SemanticMetadataState {
  readonly timeout?: import("#/contracts/behavior").DurationState;
  readonly retry?: import("#/contracts/behavior").RetryState;
  readonly identity: symbol;
  readonly kind: "group";
  readonly parent?: DeclarationRef<"group">;
  readonly description?: string;
  readonly policies: readonly DeclarationRef<"policy">[];
  readonly facets?: ScopeFacetsState;
  readonly origin?: AuthorSourceLocation;
}

/** Metadata shared by definition families that support description/examples/group. */
export interface DefinitionMetadataState {
  readonly description?: string;
  readonly examples: readonly CanonicalValue[];
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly origin?: AuthorSourceLocation;
}

/** Role vocabularies (decision 0012); packs select and generate by role. */
export type SchemaRoleState =
  | "entity"
  | "value"
  | "request"
  | "response"
  | "command"
  | "query"
  | "filter"
  | "event"
  | "view-model"
  | "config";
export type ViewRoleState =
  | "list"
  | "detail"
  | "form"
  | "dashboard"
  | "wizard"
  | "search";
export type PolicyRoleState =
  | "authentication"
  | "authorization"
  | "ownership"
  | "rate"
  | "feature-flag";
export type EventRoleState = "domain" | "integration" | "notification";
export type EventDeliveryState = "at-least-once" | "at-most-once";
export type WorkflowRoleState = "saga" | "process" | "approval" | "scheduled";
