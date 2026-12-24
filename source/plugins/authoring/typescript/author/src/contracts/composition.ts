import type {
  AuthorSourceLocation,
  DeclarationRef,
  ScopeFacetsState,
  SemanticMetadataState,
} from "#/contracts/foundation";

export interface FeatureState extends SemanticMetadataState {
  readonly moduleScope?: string;
  readonly timeout?: import("#/contracts/behavior").DurationState;
  readonly retry?: import("#/contracts/behavior").RetryState;
  readonly identity: symbol;
  readonly kind: "feature";
  readonly description?: string;
  readonly group: DeclarationRef<"group">;
  readonly origin?: AuthorSourceLocation;
}

export interface ApplicationState extends SemanticMetadataState {
  readonly timeout?: import("#/contracts/behavior").DurationState;
  readonly retry?: import("#/contracts/behavior").RetryState;
  readonly execution?: {
    readonly store: string;
    readonly workflows: readonly DeclarationRef<"workflow">[];
  };
  readonly identity: symbol;
  readonly kind: "application";
  readonly description?: string;
  readonly group?: DeclarationRef<"group">;
  readonly stores: readonly {
    readonly store: string;
    readonly read: boolean;
    readonly write: boolean;
  }[];
  readonly provides: readonly DeclarationRef<"operation">[];
  readonly consumes: readonly ConsumedOperationState[];
  readonly relays?: readonly (ConsumedOperationState & {
    readonly policies: readonly DeclarationRef<"policy">[];
  })[];
  readonly groups: readonly DeclarationRef<"group">[];
  readonly policies: readonly DeclarationRef<"policy">[];
  readonly facets?: ScopeFacetsState;
  readonly surfaces: readonly DeclarationRef<"surface">[];
  readonly theme?: DeclarationRef<"theme">;
  readonly destinations: Readonly<Record<string, ApplicationDestinationState>>;
  readonly transitions: Readonly<Record<string, ApplicationTransitionState>>;
  readonly origin?: AuthorSourceLocation;
}

export interface ApplicationDestinationState {
  readonly view: DeclarationRef<"view">;
  readonly presentation?: string;
}

export interface ApplicationTransitionState {
  readonly from: string;
  readonly to: string;
  readonly operation?: DeclarationRef<"operation">;
  readonly kind: "replace" | "overlay";
}

export interface ConsumedOperationState {
  readonly application: DeclarationRef<"application">;
  readonly operation: DeclarationRef<"operation">;
}
