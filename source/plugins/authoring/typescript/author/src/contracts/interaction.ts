import type {
  SemanticMetadataState,
  ViewRoleState,
} from "#/contracts/foundation";
import type {
  AuthorSourceLocation,
  DeclarationRef,
  OperationPortRefState,
  ValueRefState,
} from "#/contracts/foundation";

export interface PresentSourceState {
  readonly port: OperationPortRefState;
  readonly select?: readonly string[];
}

export interface PresentPartState extends SemanticMetadataState {
  readonly kind: "present";
  readonly description?: string;
  readonly source: PresentSourceState;
  readonly collection?: "list" | "table";
  readonly context?: readonly OperationInputBindingState[];
}

export interface CollectContextBindingState {
  readonly path: string;
  readonly context: string;
}

export interface CollectTargetState {
  readonly port: OperationPortRefState;
  readonly collect?: readonly string[];
  readonly context?: readonly CollectContextBindingState[];
}

export interface CollectPartState extends SemanticMetadataState {
  readonly kind: "collect";
  readonly description?: string;
  readonly target: CollectTargetState;
  readonly flow?: "inline" | "overlay" | "destination";
}

export interface OperationInputBindingState {
  readonly target: OperationPortRefState;
  readonly context: string;
}

export interface InvokePartState extends SemanticMetadataState {
  readonly kind: "invoke";
  readonly description?: string;
  readonly operation: DeclarationRef<"operation">;
  readonly context?: readonly OperationInputBindingState[];
  readonly emphasis?: "normal" | "primary" | "danger";
}

export type PartState = PresentPartState | CollectPartState | InvokePartState;

export interface ViewPresentationState {
  readonly surface: DeclarationRef<"surface">;
  readonly layout?: "flow" | "master-detail";
  readonly peers?: readonly DeclarationRef<"view">[];
}

export interface ViewState extends SemanticMetadataState {
  readonly role?: ViewRoleState;
  readonly identity: symbol;
  readonly kind: "view";
  readonly description?: string;
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly context: Readonly<Record<string, ValueRefState>>;
  readonly parts: Readonly<Record<string, PartState>>;
  readonly presentations: Readonly<Record<string, ViewPresentationState>>;
  readonly origin?: AuthorSourceLocation;
}
