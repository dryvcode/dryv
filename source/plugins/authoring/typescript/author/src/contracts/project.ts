import type { QueryState } from "#/contracts/queries";
import type {
  EventState,
  FailureState,
  OperationState,
  PolicyState,
} from "#/contracts/behavior";
import type { ApplicationState, FeatureState } from "#/contracts/composition";
import type {
  CompositePropertyState,
  EnumPropertyState,
  GenericPropertyState,
  LiteralPropertyState,
  PrimitivePropertyState,
  RecordPropertyState,
  SchemaState,
  TemporalPropertyState,
  TuplePropertyState,
  UnionPropertyState,
} from "#/contracts/definitions";
import type { ExpressionState } from "#/contracts/expressions";
import type { AuthorSourceLocation, GroupState } from "#/contracts/foundation";
import type { ViewState } from "#/contracts/interaction";
import type { SurfaceState } from "#/contracts/interfaces";
import type { WorkflowState } from "#/contracts/orchestration";
import type { ThemeState } from "#/contracts/theme";

export type AuthorDeclarationState =
  | GroupState
  | PrimitivePropertyState
  | EnumPropertyState
  | CompositePropertyState
  | LiteralPropertyState
  | UnionPropertyState
  | RecordPropertyState
  | TuplePropertyState
  | GenericPropertyState
  | TemporalPropertyState
  | SchemaState
  | QueryState
  | ExpressionState
  | PolicyState
  | FailureState
  | EventState
  | OperationState
  | ViewState
  | WorkflowState
  | SurfaceState
  | ThemeState
  | FeatureState
  | ApplicationState;

export interface AuthorInfoState {
  readonly title: string;
  readonly version: string;
  readonly description?: string;
}

export type AuthorScopedRegistry<T> = Readonly<
  Record<string, Readonly<Record<string, T>>>
>;
export type AuthorScopedOrigins = Readonly<
  Record<string, Readonly<Record<string, AuthorSourceLocation>>>
>;

export interface AuthorOriginsState {
  readonly info?: AuthorSourceLocation;
  readonly groups: Readonly<Record<string, AuthorSourceLocation>>;
  readonly primitives: AuthorScopedOrigins;
  readonly enums: AuthorScopedOrigins;
  readonly composites: AuthorScopedOrigins;
  readonly literals: AuthorScopedOrigins;
  readonly unions: AuthorScopedOrigins;
  readonly records: AuthorScopedOrigins;
  readonly tuples: AuthorScopedOrigins;
  readonly generics: AuthorScopedOrigins;
  readonly temporal: AuthorScopedOrigins;
  readonly schemas: AuthorScopedOrigins;
  readonly expressions: AuthorScopedOrigins;
  readonly policies: AuthorScopedOrigins;
  readonly failures: AuthorScopedOrigins;
  readonly events: AuthorScopedOrigins;
  readonly operations: AuthorScopedOrigins;
  readonly queries: AuthorScopedOrigins;
  readonly views: AuthorScopedOrigins;
  readonly workflows: AuthorScopedOrigins;
  readonly surfaces: AuthorScopedOrigins;
  readonly themes: AuthorScopedOrigins;
  readonly features: AuthorScopedOrigins;
  readonly applications: AuthorScopedOrigins;
}

export interface AuthorState {
  readonly representationVersion: string;
  readonly authorVersion: string;
  readonly key: string;
  readonly info: AuthorInfoState;
  readonly stores: Readonly<Record<string, StoreState>>;
  readonly rootApplications: Readonly<Record<string, ApplicationState>>;
  readonly groups: Readonly<Record<string, GroupState>>;
  readonly primitives: AuthorScopedRegistry<PrimitivePropertyState>;
  readonly enums: AuthorScopedRegistry<EnumPropertyState>;
  readonly composites: AuthorScopedRegistry<CompositePropertyState>;
  readonly literals: AuthorScopedRegistry<LiteralPropertyState>;
  readonly unions: AuthorScopedRegistry<UnionPropertyState>;
  readonly records: AuthorScopedRegistry<RecordPropertyState>;
  readonly tuples: AuthorScopedRegistry<TuplePropertyState>;
  readonly generics: AuthorScopedRegistry<GenericPropertyState>;
  readonly temporal: AuthorScopedRegistry<TemporalPropertyState>;
  readonly schemas: AuthorScopedRegistry<SchemaState>;
  readonly queries: AuthorScopedRegistry<QueryState>;
  readonly expressions: AuthorScopedRegistry<ExpressionState>;
  readonly policies: AuthorScopedRegistry<PolicyState>;
  readonly failures: AuthorScopedRegistry<FailureState>;
  readonly events: AuthorScopedRegistry<EventState>;
  readonly operations: AuthorScopedRegistry<OperationState>;
  readonly views: AuthorScopedRegistry<ViewState>;
  readonly workflows: AuthorScopedRegistry<WorkflowState>;
  readonly surfaces: AuthorScopedRegistry<SurfaceState>;
  readonly themes: AuthorScopedRegistry<ThemeState>;
  readonly features: AuthorScopedRegistry<FeatureState>;
  readonly applications: AuthorScopedRegistry<ApplicationState>;
  readonly origins: AuthorOriginsState;
}

export interface StoreState {
  readonly execution?: { readonly namespace: string };
  readonly namespaceDescriptions?: Readonly<Record<string, string>>;
  readonly extensions?: readonly string[];
  readonly description?: string;
}
export interface StoreReferenceState {
  readonly $ref: string;
}
