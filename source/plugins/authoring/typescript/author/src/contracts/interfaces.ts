import type { SemanticMetadataState } from "#/contracts/foundation";
import type {
  AuthorSourceLocation,
  DeclarationRef,
  OperationPortRefState,
} from "#/contracts/foundation";
import type { DurationState } from "#/contracts/behavior";

export type RepresentationKind =
  | "json"
  | "xml"
  | "csv"
  | "text"
  | "bytes"
  | "event-stream"
  | "json-lines"
  | "json-seq"
  | "problem";

export interface RepresentationState {
  readonly kind: RepresentationKind;
  readonly mediaType?: string;
}

export type HttpInputState =
  | {
      readonly kind:
        | "path"
        | "query"
        | "header"
        | "cookie"
        | "multipart"
        | "form";
      readonly name: string;
      /** A path or query binding that may carry a sensitive value. */
      readonly exposed?: true;
    }
  | { readonly kind: "query-object"; readonly exposed?: true }
  | { readonly kind: "body"; readonly representation: RepresentationState };

export interface HttpInputBindingState {
  readonly port: OperationPortRefState;
  readonly source: HttpInputState;
}

export interface HttpResponseHeaderState {
  readonly name: string;
  readonly value?: string;
  readonly field?: string;
}

export interface HttpCredentialState {
  readonly kind: "cookie" | "bearer";
  readonly name?: string;
  readonly maxAge?: number;
  readonly sameSite?: "lax" | "strict" | "none";
}

export interface HttpCredentialIssueState {
  readonly cookie: HttpCredentialState;
  readonly field: string;
}

export interface HttpOutputState {
  readonly status: number;
  readonly representations: readonly RepresentationState[];
  readonly headers?: readonly HttpResponseHeaderState[];
  readonly exclude?: readonly string[];
}

export interface HttpOutputBindingState {
  readonly port: OperationPortRefState;
  readonly response: HttpOutputState;
}

export interface HttpFailureState {
  readonly failure: DeclarationRef<"failure">;
  readonly status: number;
  readonly representation?: RepresentationState;
}

export interface HttpFacetState {
  readonly kind: "http";
  readonly description?: string;
  readonly method:
    | "GET"
    | "POST"
    | "PUT"
    | "PATCH"
    | "DELETE"
    | "HEAD"
    | "OPTIONS"
    | "TRACE";
  readonly path: string;
  readonly inputs: readonly HttpInputBindingState[];
  readonly outputs: readonly HttpOutputBindingState[];
  readonly failures: readonly HttpFailureState[];
  readonly auth?: readonly HttpCredentialState[];
  readonly issue?: readonly HttpCredentialIssueState[];
  readonly clear?: readonly HttpCredentialState[];
  readonly origin?: "any";
}

export interface WebSocketFacetState {
  readonly kind: "websocket";
  readonly description?: string;
  readonly path: string;
}

export type ScheduleState =
  | { readonly kind: "interval"; readonly every: DurationState }
  | {
      readonly kind: "daily";
      readonly hour: number;
      readonly minute: number;
      readonly timezone: string;
    };

export interface RpcFacetState {
  readonly kind: "rpc";
  readonly description?: string;
  readonly method?: string;
}

export interface ScheduleFacetState {
  readonly kind: "schedule";
  readonly description?: string;
  readonly schedule: ScheduleState;
}

export type FacetState =
  | HttpFacetState
  | WebSocketFacetState
  | RpcFacetState
  | ScheduleFacetState;

export type SurfaceKind = "web" | "mobile" | "desktop" | "cli" | "embedded";

export interface SurfaceState extends SemanticMetadataState {
  readonly identity: symbol;
  readonly kind: "surface";
  readonly surfaceKind: SurfaceKind;
  readonly description?: string;
  readonly group?: DeclarationRef<"group">;
  readonly origin?: AuthorSourceLocation;
}
