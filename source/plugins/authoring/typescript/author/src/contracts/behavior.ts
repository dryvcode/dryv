import type { SchemaFieldRefState } from "#/contracts/definitions";
import type {
  AuthorSourceLocation,
  DeclarationRef,
  EventDeliveryState,
  EventRoleState,
  ExecutionMode,
  OperationPortRefState,
  PolicyRoleState,
  SemanticMetadataState,
  TypeExpressionState,
  ValueRefState,
  ValueTargetRef,
} from "#/contracts/foundation";
import type {
  HttpFacetState,
  RpcFacetState,
  ScheduleFacetState,
  WebSocketFacetState,
} from "#/contracts/interfaces";
import type {
  DatabaseFailureState,
  MutationState,
  OperationCheckState,
} from "#/contracts/persistence";

export interface PolicyContextState {
  readonly requires?: Readonly<Record<string, ValueTargetRef>>;
  readonly provides?: Readonly<Record<string, ValueTargetRef>>;
}

export interface PolicyState extends SemanticMetadataState {
  readonly role?: PolicyRoleState;
  readonly identity: symbol;
  readonly kind: "policy";
  readonly description?: string;
  readonly context?: PolicyContextState;
  readonly rule?: DeclarationRef<"expression">;
  readonly decides?: DeclarationRef<"operation">;
  readonly custom?: true;
  readonly includes?: readonly DeclarationRef<"policy">[];
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly origin?: AuthorSourceLocation;
}

export interface FailureState extends SemanticMetadataState {
  readonly identity: symbol;
  readonly kind: "failure";
  readonly code: string;
  readonly description?: string;
  readonly payload?: TypeExpressionState;
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly origin?: AuthorSourceLocation;
}

export type EventListenerState =
  | {
      readonly kind: "operation";
      readonly operation: DeclarationRef<"operation">;
    }
  | {
      readonly kind: "workflow";
      readonly workflow: DeclarationRef<"workflow">;
    };

export interface LiveDeliveryState {
  readonly path: string;
  readonly policies: AccessState["policies"];
  readonly scope?: readonly OperationScopeBindingState[];
  readonly across?: true;
}

export interface EventState extends SemanticMetadataState {
  readonly role?: EventRoleState;
  readonly identity: symbol;
  readonly kind: "event";
  readonly description?: string;
  readonly payload?: ValueRefState;
  readonly delivery?: EventDeliveryState;
  readonly live?: LiveDeliveryState;
  readonly listeners: readonly EventListenerState[];
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly origin?: AuthorSourceLocation;
}

export interface DurationState {
  readonly seconds: number;
}

export interface PolicyEitherState {
  readonly either: readonly DeclarationRef<"policy">[];
}

export interface AccessState {
  readonly authenticated: boolean;
  /** Every entry must pass; an `either` entry passes if one member does. */
  readonly policies: readonly (DeclarationRef<"policy"> | PolicyEitherState)[];
}

export interface TrustedKeyState {
  readonly trusted: string;
}

export interface RateLimitState {
  readonly limit: number;
  readonly window: DurationState;
  readonly key: TrustedKeyState | OperationPortRefState;
}

export interface CacheState {
  readonly ttl: DurationState;
  readonly shared: boolean;
}

export interface TransactionState {
  readonly required: boolean;
}

export interface RetryState {
  readonly maxAttempts: number;
  readonly backoff?: DurationState;
  readonly growth?: "fixed" | "exponential";
  readonly ceiling?: DurationState;
  readonly deadline?: "attempt" | "call";
}

export interface StreamLimitsState {
  readonly messageBytes?: number;
  readonly messages?: number;
  readonly idle?: DurationState;
  readonly buffer?: number;
  readonly pressure?: "wait" | "fail";
  readonly halfClose?: "allowed" | "refused";
  readonly partial?: "failure" | "end";
  readonly resume?: {
    readonly kind: "reopen" | "cursor";
    readonly cursor?: string;
  };
}

export interface IdempotencyState {
  readonly key: OperationPortRefState | "client";
  readonly boundary: OperationScopeBindingState["source"] | "caller";
  readonly retention: DurationState;
}

export interface AuditState {
  readonly required: boolean;
}

export interface ExecutionState {
  readonly mode: ExecutionMode;
  readonly timeout?: DurationState;
  readonly rateLimits?: readonly RateLimitState[];
  readonly cache?: CacheState;
  readonly transaction?: TransactionState;
  readonly retry?: RetryState;
  readonly job?: {
    readonly inspect: "submitter";
    readonly cancel: "submitter";
    readonly progress: "units";
    readonly recovery: "resume-queued";
  };
  readonly approval?: readonly OperationPortRefState[];
  readonly expiry?: DurationState;
  readonly stream?: StreamLimitsState;
  readonly idempotency?: IdempotencyState;
  readonly audit?: AuditState;
  readonly invalidates: readonly DeclarationRef<"operation">[];
}

export type OperationRoleState =
  | "create"
  | "update"
  | "delete"
  | "detail"
  | "list"
  | "search"
  | "validate"
  | "transform"
  | "action";

/** Named fields in declaration order, or one schema whose fields are the input. */
export type OperationInputState =
  | {
      readonly kind: "fields";
      readonly fields: readonly {
        readonly name: string;
        readonly value: ValueRefState;
        readonly sensitive?: true;
        readonly stream?: true;
      }[];
    }
  | { readonly kind: "schema"; readonly schema: DeclarationRef<"schema"> };

export interface OperationOutputState {
  readonly value: ValueRefState;
  readonly array?: true;
  readonly stream?: true;
}

export type OperationQuerySourceState =
  | { readonly kind: "input"; readonly port: OperationPortRefState }
  | {
      readonly kind: "policy";
      readonly source: OperationScopeBindingState["source"];
    };

export interface OperationQueryState {
  readonly query: DeclarationRef<"query">;
  readonly bindInputSchema?: true;
  readonly parameters: Readonly<Record<string, OperationQuerySourceState>>;
  readonly envelope?: Readonly<
    Record<string, "rows" | "total" | "limit" | "offset" | "next" | "facets">
  >;
  readonly missing?: DeclarationRef<"failure">;
}

export interface OperationScopeBindingState {
  /** Relations followed from the operation's record to the one holding `target`. */
  readonly through?: readonly SchemaFieldRefState[];
  readonly anyOf?: true;
  readonly target: SchemaFieldRefState;
  readonly source: {
    readonly policy: DeclarationRef<"policy">;
    readonly name: string;
  };
}

export interface OperationScopeState {
  readonly bindings: readonly OperationScopeBindingState[];
}

export interface OperationEffectsState {
  readonly reads: readonly string[];
  readonly writes: readonly string[];
  readonly external: boolean;
  readonly transaction: "participant" | "forbidden";
}
export interface OperationFailureFieldState {
  readonly failure: DeclarationRef<"failure">;
  readonly input: OperationPortRefState;
}

export interface OperationState extends SemanticMetadataState {
  readonly effects?: OperationEffectsState;
  readonly identity: symbol;
  readonly kind: "operation";
  readonly unknownProperties?: "reject" | "strip" | "keep";
  readonly description?: string;
  readonly group?: DeclarationRef<"group">;
  readonly feature?: DeclarationRef<"feature">;
  readonly role?: OperationRoleState;
  readonly cost?: "cheap" | "costly";
  readonly input?: OperationInputState;
  readonly output?: OperationOutputState;
  readonly failures: readonly DeclarationRef<"failure">[];
  readonly failureFields?: readonly OperationFailureFieldState[];
  readonly emits: readonly DeclarationRef<"event">[];
  readonly emissions?: readonly import("#/contracts/execution").EventEmissionState[];
  readonly access: AccessState;
  readonly scope?: OperationScopeState;
  readonly across?: readonly DeclarationRef<"schema">[];
  readonly query?: OperationQueryState;
  readonly mutation?: MutationState;
  readonly checks?: readonly OperationCheckState[];
  readonly databaseFailures?: readonly DatabaseFailureState[];
  readonly execution: ExecutionState;
  readonly facets: {
    readonly http?: HttpFacetState;
    readonly websocket?: WebSocketFacetState;
    readonly rpc?: RpcFacetState;
    readonly schedule?: ScheduleFacetState;
  };
  readonly origin?: AuthorSourceLocation;
}
