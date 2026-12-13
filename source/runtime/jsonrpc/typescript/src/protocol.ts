/** JSON-RPC 2.0 message shapes and constants of the Dryv protocol (dryv: docs/documentation/reference/protocols/rpc.md). */
import type { RpcErrorObject } from "./errors.ts";

export const PROTOCOL_VERSION = "1";

/** Protocol methods. `rpc.` is reserved by JSON-RPC and never used. */
export const METHOD_INITIALIZE = "initialize";
export const METHOD_INITIALIZED = "initialized";
export const METHOD_CANCEL = "cancel";
export const METHOD_EVENT = "event";
export const METHOD_SUBSCRIBE = "subscribe";
export const METHOD_PROGRESS = "progress";

/** The method namespace reserved for the agent port. */
export const AGENT_NAMESPACE = "agent.";

export type RpcId = string | number;
export type RpcParams = Record<string, unknown>;

export interface RpcRequest {
  jsonrpc: "2.0";
  id: RpcId;
  method: string;
  params?: RpcParams;
}

export interface RpcNotificationMessage {
  jsonrpc: "2.0";
  method: string;
  params?: RpcParams;
}

export interface RpcSuccess {
  jsonrpc: "2.0";
  id: RpcId | null;
  result: unknown;
}

export interface RpcFailure {
  jsonrpc: "2.0";
  id: RpcId | null;
  error: RpcErrorObject;
}

export type RpcMessage = RpcRequest | RpcNotificationMessage | RpcSuccess | RpcFailure;

export interface PeerInfo {
  name: string;
  version: string;
}

/** What the client sends in `initialize`. */
export interface InitializeParams {
  protocol_version: string;
  client: PeerInfo;
  token?: string;
}

export interface InitializeResult {
  protocol_version: string;
  daemon_version: string;
  capabilities: Record<string, unknown>;
}

/** Params of the `event` notification. */
export interface EventParams<T = unknown> {
  /** The Event's registry name. */
  event: string;
  /** Position in the daemon's Event log. */
  seq: number;
  /** What the Event concerns, when it concerns one thing, such as a checkout. */
  scope?: string;
  payload: T;
}

/** Params of the `progress` notification. */
export interface ProgressParams {
  id: RpcId;
  message?: string;
  done?: number;
  total?: number;
}

/** Params of `cancel`. */
export interface CancelParams {
  id: RpcId;
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isResponse(message: Record<string, unknown>): message is Record<string, unknown> & (RpcSuccess | RpcFailure) {
  return !("method" in message) && ("result" in message || "error" in message);
}

/** Follow the daemon's Events, not only those of this connection's own requests. */
export interface SubscribeParams {
  /** Event names to follow; all when absent. */
  events?: string[];
  /** Scopes to follow; all when absent. Events without a scope are always included. */
  scopes?: string[];
  /** The last sequence number already seen; later retained Events are replayed. */
  after?: number;
  /** The `epoch` that `after` belongs to. */
  epoch?: string;
}

export interface SubscribeResult {
  epoch: string;
  seq: number;
  /** Some Events after `after` are gone: reload the state they described. */
  truncated: boolean;
}
