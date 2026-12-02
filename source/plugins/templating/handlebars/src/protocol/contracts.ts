export const TEMPLATE_PROTOCOL_VERSION = "dryv.templates/v1alpha1" as const;
export const TEMPLATE_SERVER_KIND = "TEMPLATE_SERVER" as const;

export type JsonScalar = string | number | boolean | null;
export type JsonValue = JsonScalar | readonly JsonValue[] | JsonObject;

export interface JsonObject {
  readonly [key: string]: JsonValue;
}

export interface SessionOpenRequest {
  readonly clientId: string;
}

export interface SessionOpenResponse {
  readonly sessionId: string;
}

export interface SessionAttach {
  readonly type: "session.attach";
  readonly clientId: string;
  readonly sessionId: string;
}

export interface SessionAttached {
  readonly type: "session.attached";
  readonly sessionId: string;
}

export interface SessionClose {
  readonly type: "session.close";
  readonly clientId: string;
  readonly sessionId: string;
}

export interface SessionClosed {
  readonly type: "session.closed";
  readonly sessionId: string;
}

export interface TemplatePut {
  readonly type: "template.put";
  readonly templateId: string;
  readonly content: string;
}

export interface TemplateReady {
  readonly type: "template.ready";
  readonly templateId: string;
}

export interface RenderFileRequest {
  readonly type: "render.file";
  readonly fileId: string;
  readonly templateId: string;
  readonly context: JsonObject;
  readonly configuration: JsonObject;
}

export interface FileStarted {
  readonly type: "file.started";
  readonly fileId: string;
}

export interface FileChunk {
  readonly type: "file.chunk";
  readonly fileId: string;
  readonly content: string;
}

export interface FileDiagnostic {
  readonly type: "file.diagnostic";
  readonly fileId: string;
  readonly message: string;
  readonly code?: string;
}

export interface FileCompleted {
  readonly type: "file.completed";
  readonly fileId: string;
}

export interface FileFailed {
  readonly type: "file.failed";
  readonly fileId: string;
  readonly message: string;
}

export interface ServerInfo {
  readonly kind: typeof TEMPLATE_SERVER_KIND;
  readonly name: string;
  readonly version: string;
  readonly protocolVersion: typeof TEMPLATE_PROTOCOL_VERSION;
  readonly ready: boolean;
  readonly websocketUrl: string;
  readonly sessionUrl: string;
  readonly capabilities: readonly string[];
}

export type TemplateClientMessage =
  | SessionAttach
  | SessionClose
  | TemplatePut
  | RenderFileRequest;

export type TemplateServerMessage =
  | SessionAttached
  | SessionClosed
  | TemplateReady
  | FileStarted
  | FileChunk
  | FileDiagnostic
  | FileCompleted
  | FileFailed;
