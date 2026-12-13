/**
 * A small in-process JSON-RPC daemon that follows the Dryv protocol, for tests of generated
 * clients. It is not a real daemon: it answers from the handlers you give it.
 */
import { createServer, type Server } from "node:net";

import { RpcError, RpcErrorCode } from "./errors.ts";
import { LineDecoder, encodeMessage, parseLineStrict } from "./framing.ts";
import {
  AGENT_NAMESPACE,
  METHOD_CANCEL,
  METHOD_EVENT,
  METHOD_INITIALIZE,
  METHOD_INITIALIZED,
  METHOD_PROGRESS,
  METHOD_SUBSCRIBE,
  PROTOCOL_VERSION,
  isRecord,
  type ProgressParams,
  type RpcId,
  type RpcParams,
} from "./protocol.ts";

export interface HandlerContext {
  requestId: RpcId;
  /** Aborted when the client sends `cancel` for this request. */
  signal: AbortSignal;
  /** Sends an `event` notification to the client. */
  emit(event: string, payload: unknown, scope?: string): void;
  /** Sends a `progress` notification for this request. */
  progress(progress: Omit<ProgressParams, "id">): void;
}

export type MockHandler = (params: RpcParams, context: HandlerContext) => unknown | Promise<unknown>;

export interface MockServerOptions {
  handlers: Record<string, MockHandler>;
  /** When set, `initialize` must carry this token. */
  token?: string;
  daemonVersion?: string;
  protocolVersion?: string;
}

/** The protocol engine: feed it lines, it calls `write` with lines to send. */
export class MockServer {
  private readonly aborts = new Map<RpcId, AbortController>();
  private readonly decoder = new LineDecoder();
  private initialized = false;
  private seq = 0;
  private scopes: unknown[] | undefined;
  /** True once the session must be closed (after an unauthorized handshake). */
  closing = false;

  constructor(
    private readonly options: MockServerOptions,
    private readonly write: (line: string) => void,
    private readonly close: () => void = () => {},
  ) {}

  push(chunk: Uint8Array | string): void {
    for (const line of this.decoder.push(chunk)) void this.handleLine(line);
  }

  async handleLine(line: string): Promise<void> {
    const parsed = parseLineStrict(line);
    if (parsed.kind === "parse_error") {
      this.respondError(null, new RpcError(RpcErrorCode.ParseError, "parse error"));
      return;
    }
    if (parsed.kind === "invalid") {
      this.respondError(null, new RpcError(RpcErrorCode.InvalidRequest, "invalid request"));
      return;
    }
    const message = parsed.value;
    const method = message.method;
    if (typeof method !== "string") return;
    const params = isRecord(message.params) ? message.params : {};
    const hasId = "id" in message && message.id !== undefined && message.id !== null;
    const id = message.id as RpcId;
    if (method === METHOD_CANCEL) {
      this.aborts.get(params.id as RpcId)?.abort();
      return;
    }
    if (method === METHOD_INITIALIZED || !hasId) return;
    if (method === METHOD_INITIALIZE) {
      if (this.options.token !== undefined && params.token !== this.options.token) {
        this.respondError(id, new RpcError(RpcErrorCode.Unauthorized, "unauthorized"));
        this.closing = true;
        this.close();
        return;
      }
      const expected = this.options.protocolVersion ?? PROTOCOL_VERSION;
      if (params.protocol_version !== expected) {
        this.respondError(id, new RpcError(RpcErrorCode.ProtocolMismatch, `daemon speaks protocol ${expected}`));
        this.closing = true;
        this.close();
        return;
      }
      this.initialized = true;
      this.respond(id, {
        protocol_version: this.options.protocolVersion ?? PROTOCOL_VERSION,
        daemon_version: this.options.daemonVersion ?? "0.1.0",
        capabilities: { events: true, progress: true, cancel: true, resume: true },
      });
      return;
    }
    if (!this.initialized) {
      this.respondError(id, new RpcError(RpcErrorCode.NotInitialized, "not initialized"));
      return;
    }
    if (method.startsWith(AGENT_NAMESPACE)) {
      this.respondError(id, new RpcError(RpcErrorCode.NotAvailable, "not available"));
      return;
    }
    // One session and nothing retained: enough for clients under test.
    if (method === METHOD_SUBSCRIBE) {
      this.scopes = Array.isArray(params.scopes) ? params.scopes : undefined;
      this.respond(id, { epoch: "mock", seq: this.seq, truncated: params.after !== undefined });
      return;
    }
    const handler = this.options.handlers[method];
    if (!handler) {
      this.respondError(id, new RpcError(RpcErrorCode.MethodNotFound, `method not found: ${method}`));
      return;
    }
    const controller = new AbortController();
    this.aborts.set(id, controller);
    try {
      const result = await handler(params, {
        requestId: id,
        signal: controller.signal,
        emit: (event, payload, scope) => {
          if (scope !== undefined && this.scopes && !this.scopes.includes(scope)) return;
          const params = { event, seq: ++this.seq, ...(scope === undefined ? {} : { scope }), payload };
          this.write(encodeMessage({ jsonrpc: "2.0", method: METHOD_EVENT, params }));
        },
        progress: (progress) =>
          this.write(encodeMessage({ jsonrpc: "2.0", method: METHOD_PROGRESS, params: { id, ...progress } })),
      });
      this.respond(id, result === undefined ? null : result);
    } catch (error) {
      this.respondError(
        id,
        controller.signal.aborted
          ? new RpcError(RpcErrorCode.Cancelled, "cancelled")
          : error instanceof RpcError
            ? error
            : new RpcError(RpcErrorCode.InternalError, String(error)),
      );
    } finally {
      this.aborts.delete(id);
    }
  }

  private respond(id: RpcId, result: unknown): void {
    this.write(encodeMessage({ jsonrpc: "2.0", id, result }));
  }

  private respondError(id: RpcId | null, error: RpcError): void {
    this.write(encodeMessage({ jsonrpc: "2.0", id, error: error.toObject() }));
  }
}

/** Serves one client on stdin and stdout. Use it as the entry point of a mock daemon script. */
export function serveStdio(options: MockServerOptions): void {
  const server = new MockServer(options, (line) => process.stdout.write(line), () => process.exit(0));
  process.stdin.on("data", (chunk: Buffer) => server.push(chunk));
  process.stdin.on("end", () => process.exit(0));
}

/** Listens on a Unix socket or Windows named pipe path. Close the returned server when done. */
export function serveSocket(path: string, options: MockServerOptions): Promise<Server> {
  return new Promise((resolve, reject) => {
    const listener = createServer((socket) => {
      const server = new MockServer(options, (line) => socket.write(line), () => socket.end());
      socket.on("data", (chunk) => server.push(chunk));
      socket.on("error", () => {});
    });
    listener.once("error", reject);
    listener.listen(path, () => resolve(listener));
  });
}

/** The conformance fixture contract: users.get, users.touch, system.ping. */
export const FIXTURE_TOKEN = "fixture-token";

const fixtureProfile = (id: unknown) => ({
  id,
  externalCustomerId: "c1",
  displayName: "Ada",
  status: "active",
  createdAt: "2026-01-01T00:00:00Z",
});

export const fixtureHandlers: Record<string, MockHandler> = {
  "users.get": (params) => {
    if (typeof params.id !== "string") throw new RpcError(RpcErrorCode.InvalidParams, "invalid params");
    if (params.id !== "u1") {
      throw new RpcError(RpcErrorCode.Failure, "user not found", { failure: "user_not_found", payload: params.id });
    }
    return fixtureProfile("u1");
  },
  "users.touch": (params, context) => {
    if (typeof params.id !== "string") throw new RpcError(RpcErrorCode.InvalidParams, "invalid params");
    context.emit("UserCreated", fixtureProfile(params.id));
    return null;
  },
  "system.ping": () => null,
};

export const fixtureOptions: MockServerOptions = { handlers: fixtureHandlers, token: FIXTURE_TOKEN };

export interface Transcript {
  description: string;
  steps: ({ send: unknown } | { recv: unknown })[];
}

/** Runs one conformance transcript against a fresh mock session; returns the mismatch, or undefined. */
export async function runTranscript(transcript: Transcript, options: MockServerOptions = fixtureOptions): Promise<string | undefined> {
  const received: string[] = [];
  const server = new MockServer(options, (line) => received.push(line.trimEnd()));
  for (const [index, step] of transcript.steps.entries()) {
    if ("send" in step) {
      const line = typeof step.send === "string" ? step.send : JSON.stringify(step.send);
      await server.handleLine(line);
    } else {
      const got = received.shift();
      if (got === undefined) return `step ${index}: expected a message, got none`;
      if (JSON.stringify(wildcard(sorted(JSON.parse(got)), step.recv)) !== JSON.stringify(sorted(step.recv))) {
        return `step ${index}: expected ${JSON.stringify(step.recv)}, got ${got}`;
      }
    }
  }
  return received.length === 0 ? undefined : `unexpected extra message: ${received[0]}`;
}

function sorted(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(sorted);
  if (isRecord(value)) return Object.fromEntries(Object.keys(value).sort().map((k) => [k, sorted(value[k])]));
  return value;
}

/** A `message` of "*" in the expectation matches any message in the received error. */
function wildcard(got: unknown, expected: unknown): unknown {
  if (isRecord(got) && isRecord(expected) && isRecord(got.error) && isRecord(expected.error) && expected.error.message === "*") {
    return sorted({ ...got, error: { ...got.error, message: "*" } });
  }
  return got;
}
