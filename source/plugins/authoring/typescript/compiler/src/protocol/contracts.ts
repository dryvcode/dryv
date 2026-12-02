export type JsonPrimitive = string | number | boolean | null;
export type JsonValue =
  | JsonPrimitive
  | readonly JsonValue[]
  | { readonly [key: string]: JsonValue };
export type JsonObject = { readonly [key: string]: JsonValue };
export interface ProtocolSourceLocation {
  readonly path: string;
  readonly line?: number;
  readonly column?: number;
}
export interface CompileRequest {
  readonly type: "compile-request";
  readonly session_id: string;
  readonly entrypoint: string;
  readonly protocol_versions: readonly string[];
  readonly runtime_ir_versions: readonly string[];
  readonly batch_size: number;
}
export interface CancelRequest {
  readonly type: "cancel-request";
  readonly session_id: string;
}
export type ClientMessage = CompileRequest | CancelRequest;
export interface CanonicalRecord {
  readonly kind:
    | "info"
    | "group"
    | "property-primitive"
    | "property-enum"
    | "property-composite"
    | "property-literal"
    | "property-union"
    | "property-record"
    | "property-tuple"
    | "property-generic"
    | "property-temporal"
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
    | "application"
    | "store";
  readonly name?: string;
  readonly value: JsonObject;
  readonly source?: ProtocolSourceLocation;
}
export type ServerMessage =
  | {
      readonly type: "provider-hello";
      readonly compiler_id: string;
      readonly compiler_version: string;
      readonly author_version: string;
      readonly author_compatibility: string;
      readonly author_representation: string;
      readonly protocol_versions: readonly string[];
      readonly runtime_ir_versions: readonly string[];
    }
  | {
      readonly type: "begin";
      readonly session_id: string;
      readonly protocol_version: string;
      readonly runtime_ir_version: string;
      readonly document_key: string;
      readonly author_version: string;
      readonly compiler_version: string;
      readonly author_representation: string;
      readonly source: ProtocolSourceLocation;
    }
  | {
      readonly type: "batch";
      readonly session_id: string;
      readonly seq: number;
      readonly items: readonly CanonicalRecord[];
    }
  | {
      readonly type: "diagnostic";
      readonly session_id: string;
      readonly severity: "info" | "warning" | "error";
      readonly code: string;
      readonly message: string;
      readonly source?: ProtocolSourceLocation;
    }
  | {
      readonly type: "end";
      readonly session_id: string;
      readonly seq: number;
      readonly item_count: number;
      readonly digest: string;
    }
  | {
      readonly type: "error";
      readonly session_id: string;
      readonly code: string;
      readonly message: string;
      readonly source?: ProtocolSourceLocation;
    }
  | {
      readonly type: "cancelled";
      readonly session_id: string;
      readonly message: string;
    };
