import { hostname } from "node:os";

import type {
  ActivityEvent,
  ActivityStreamRef,
  ClientKind,
  ClientSessionError,
  ClientSessionOpened,
  SubscriptionOpened,
} from "#root/src/contracts/session.js";
import { CLI_VERSION } from "#root/src/version.js";
import {
  encodeClientHello,
  encodeHeartbeat,
  encodeSubscription,
  encodeUnsubscribe,
  parseClientSessionMessageText,
} from "./protocol/session.ts";

export interface ClientSessionConnectOptions {
  readonly clientId?: string;
  readonly kind?: ClientKind;
  readonly version?: string;
}

export type ActivityListener = (event: ActivityEvent) => void;

interface PendingSubscription {
  readonly resolve: (subscription: SubscriptionOpened) => void;
  readonly reject: (error: Error) => void;
  readonly timeout: ReturnType<typeof setTimeout>;
}

function sessionUrl(baseUrl: string): URL {
  const url = new URL(baseUrl);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new TypeError("Dryv API URL must use http or https");
  }
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = `${url.pathname.replace(/\/+$/, "")}/v1/session`;
  url.search = "";
  url.hash = "";
  return url;
}

function closeSocket(socket: WebSocket): void {
  try {
    if (
      socket.readyState !== WebSocket.CLOSED &&
      socket.readyState !== WebSocket.CLOSING
    ) {
      socket.close();
    }
  } catch {
    // Ignore connection teardown races.
  }
}

export class DryvClientSession {
  readonly sessionId: string;
  readonly heartbeatIntervalSeconds: number;
  readonly heartbeatTimeoutSeconds: number;

  private readonly socket: WebSocket;
  private readonly listeners = new Set<ActivityListener>();
  private readonly sequences = new Map<string, number>();
  private heartbeatSequence = 0;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private pendingSubscription: PendingSubscription | null = null;
  private closed = false;
  private readonly closedPromise: Promise<void>;
  private resolveClosed: (() => void) | null = null;

  private constructor(socket: WebSocket, opened: ClientSessionOpened) {
    this.socket = socket;
    this.sessionId = opened.sessionId;
    this.heartbeatIntervalSeconds = opened.heartbeatIntervalSeconds;
    this.heartbeatTimeoutSeconds = opened.heartbeatTimeoutSeconds;
    this.closedPromise = new Promise<void>((resolve) => {
      this.resolveClosed = resolve;
    });
    this.installListeners();
    this.heartbeatTimer = setInterval(
      () => this.sendHeartbeat(),
      this.heartbeatIntervalSeconds * 1000,
    );
  }

  static async connect(
    baseUrl: string,
    options: ClientSessionConnectOptions = {},
  ): Promise<DryvClientSession> {
    const socket = new WebSocket(sessionUrl(baseUrl));
    const clientId = options.clientId ?? `dryv-cli@${hostname()}`;
    const kind = options.kind ?? "CLI";
    const version = options.version ?? CLI_VERSION;

    return await new Promise<DryvClientSession>((resolve, reject) => {
      let settled = false;
      const timeout = setTimeout(() => {
        if (settled) return;
        settled = true;
        closeSocket(socket);
        reject(new Error("Dryv client session handshake timed out"));
      }, 10_000);

      const fail = (error: Error): void => {
        if (settled) return;
        settled = true;
        clearTimeout(timeout);
        closeSocket(socket);
        reject(error);
      };

      const onOpen = (): void => {
        socket.send(encodeClientHello(clientId, kind, version));
      };
      const onMessage = (message: MessageEvent): void => {
        if (typeof message.data !== "string") {
          fail(
            new Error(
              "Dryv client session returned a binary handshake message",
            ),
          );
          return;
        }
        try {
          const parsed = parseClientSessionMessageText(message.data);
          if (parsed.type === "session.error") {
            fail(parsed.error);
            return;
          }
          if (parsed.type !== "session.opened") {
            throw new TypeError(
              `expected session.opened, received ${parsed.type}`,
            );
          }
          settled = true;
          clearTimeout(timeout);
          socket.removeEventListener("open", onOpen);
          socket.removeEventListener("message", onMessage);
          socket.removeEventListener("error", onError);
          socket.removeEventListener("close", onClose);
          resolve(new DryvClientSession(socket, parsed.opened));
        } catch (error: unknown) {
          fail(error instanceof Error ? error : new Error(String(error)));
        }
      };
      const onError = (event: Event): void => {
        const detail =
          event instanceof ErrorEvent && event.message
            ? `: ${event.message}`
            : "";
        fail(new Error(`Could not connect to Dryv client session${detail}`));
      };
      const onClose = (): void =>
        fail(new Error("Dryv client session closed during handshake"));

      socket.addEventListener("open", onOpen, { once: true });
      socket.addEventListener("message", onMessage);
      socket.addEventListener("error", onError, { once: true });
      socket.addEventListener("close", onClose, { once: true });
    });
  }

  onActivity(listener: ActivityListener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  lastSequence(stream: ActivityStreamRef): number | null {
    return this.sequences.get(this.streamKey(stream)) ?? null;
  }

  async subscribe(
    stream: ActivityStreamRef,
    afterSequence: number | null = null,
  ): Promise<SubscriptionOpened> {
    if (this.closed) throw new Error("Dryv client session is closed");
    if (this.pendingSubscription !== null) {
      throw new Error(
        "another Dryv activity subscription is already being opened",
      );
    }

    return await new Promise<SubscriptionOpened>((resolve, reject) => {
      const timeout = setTimeout(
        () => {
          if (this.pendingSubscription === null) return;
          this.pendingSubscription = null;
          reject(new Error("Dryv activity subscription timed out"));
        },
        Math.min(this.heartbeatTimeoutSeconds * 1000, 10_000),
      );
      this.pendingSubscription = { resolve, reject, timeout };
      this.socket.send(encodeSubscription(stream, afterSequence));
    });
  }

  async unsubscribe(subscriptionId: string): Promise<void> {
    if (this.closed) return;
    this.socket.send(encodeUnsubscribe(subscriptionId));
  }

  async waitUntilClosed(): Promise<void> {
    await this.closedPromise;
  }

  async close(): Promise<void> {
    if (this.closed) return;
    this.closed = true;
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    this.rejectPending(new Error("Dryv client session closed"));
    closeSocket(this.socket);
    this.resolveClosed?.();
    this.resolveClosed = null;
  }

  private installListeners(): void {
    this.socket.addEventListener("message", (message) => {
      if (typeof message.data !== "string") return;
      try {
        const parsed = parseClientSessionMessageText(message.data);
        if (parsed.type === "session.error") {
          this.rejectPending(parsed.error);
          return;
        }
        if (parsed.type === "subscription.opened") {
          const pending = this.pendingSubscription;
          if (pending !== null) {
            this.pendingSubscription = null;
            clearTimeout(pending.timeout);
            pending.resolve(parsed.subscription);
          }
          return;
        }
        if (parsed.type === "activity.event") {
          this.sequences.set(
            this.streamKey(parsed.event.stream),
            parsed.event.sequence,
          );
          for (const listener of this.listeners) listener(parsed.event);
        }
      } catch (error: unknown) {
        this.rejectPending(
          error instanceof Error ? error : new Error(String(error)),
        );
      }
    });

    this.socket.addEventListener("close", () => this.markClosed(), {
      once: true,
    });
    this.socket.addEventListener("error", () => {
      this.rejectPending(new Error("Dryv client session connection failed"));
    });
  }

  private sendHeartbeat(): void {
    if (this.closed || this.socket.readyState !== WebSocket.OPEN) return;
    this.heartbeatSequence += 1;
    this.socket.send(encodeHeartbeat(this.heartbeatSequence));
  }

  private markClosed(): void {
    if (this.closed) return;
    this.closed = true;
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    this.rejectPending(new Error("Dryv client session disconnected"));
    this.resolveClosed?.();
    this.resolveClosed = null;
  }

  private rejectPending(error: Error | ClientSessionError): void {
    const pending = this.pendingSubscription;
    if (pending === null) return;
    this.pendingSubscription = null;
    clearTimeout(pending.timeout);
    pending.reject(error);
  }

  private streamKey(stream: ActivityStreamRef): string {
    return `${stream.kind}:${stream.id ?? ""}`;
  }
}
