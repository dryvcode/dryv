import { expect, test } from "bun:test";

import { DryvApiClient } from "#root/src/api/client.js";
import { DryvClientSession } from "#root/src/api/session.js";
import { EngineRequest } from "#root/src/contracts/foundation.js";
import { JsonObject } from "#root/src/contracts/json.js";

/** The Engine needs no key or token: clients send no credential and no auth frame. */

const SERVER_INFO = {
  kind: "DRYV_API",
  name: "Dryv API",
  version: "0.0.1",
  protocol_version: "dryv.api/v1alpha1",
  url: "http://127.0.0.1:8750",
  capabilities: [],
  engine: {
    engine_version: "0.0.1",
    operations: [],
    contract_version: "dryv.engine/v1alpha1",
    documents: [],
    workspace_file_kinds: [],
    environment_protocol_versions: [],
    authoring_protocol_versions: [],
    runtime_ir_versions: [],
    workflows: [],
  },
  template_servers: [],
  client_session: null,
  max_request_body_bytes: null,
};

function fakeWebSocket(
  sent: Record<string, unknown>[],
  reply: (message: Record<string, unknown>) => unknown,
): typeof WebSocket {
  class FakeWebSocket extends EventTarget {
    readyState: number = WebSocket.CONNECTING;
    bufferedAmount = 0;
    constructor() {
      super();
      queueMicrotask(() => {
        this.readyState = WebSocket.OPEN;
        this.dispatchEvent(new Event("open"));
      });
    }
    send(raw: string): void {
      const message = JSON.parse(raw) as Record<string, unknown>;
      sent.push(message);
      const answer = reply(message);
      if (answer !== null)
        queueMicrotask(() =>
          this.dispatchEvent(
            new MessageEvent("message", { data: JSON.stringify(answer) }),
          ),
        );
    }
    close(): void {
      this.readyState = WebSocket.CLOSED;
    }
  }
  return FakeWebSocket as unknown as typeof WebSocket;
}

test("HTTP requests carry no Authorization header", async () => {
  const previous = globalThis.fetch;
  let authorization: string | null = "unset";
  globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
    authorization = new Headers(init?.headers).get("Authorization");
    return Response.json(SERVER_INFO);
  }) as typeof fetch;
  try {
    await new DryvApiClient("http://127.0.0.1:8750").info();
    expect(authorization).toBeNull();
  } finally {
    globalThis.fetch = previous;
  }
});

test("generation sends generation.start as its first frame", async () => {
  const previous = globalThis.WebSocket;
  const previousFetch = globalThis.fetch;
  const sent: Record<string, unknown>[] = [];
  globalThis.WebSocket = fakeWebSocket(sent, () => null);
  globalThis.fetch = (async () =>
    Response.json({ missing: [] })) as unknown as typeof fetch;
  try {
    void new DryvApiClient("http://127.0.0.1:8750").generate(
      new EngineRequest("r1", [], new JsonObject()),
      () => {},
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(sent.map((message) => message.type)).toEqual(["generation.start"]);
    expect(sent[0]?.options).toEqual({
      omit_completion_trace: true,
      path_table: true,
      stream_artifacts: true,
    });
  } finally {
    globalThis.WebSocket = previous;
    globalThis.fetch = previousFetch;
  }
});

test("authoring streams compiler frames without an auth frame", async () => {
  const previous = globalThis.WebSocket;
  const sent: Record<string, unknown>[] = [];
  globalThis.WebSocket = fakeWebSocket(sent, () => null);
  async function* frames(): AsyncIterable<string> {
    yield JSON.stringify({ type: "begin" });
  }
  try {
    void new DryvApiClient("http://127.0.0.1:8750", {
      timeoutMs: 50,
    })
      .ingestAuthoring("session-1", "build-1", frames())
      .catch(() => {});
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(sent).toEqual([{ type: "begin" }]);
  } finally {
    globalThis.WebSocket = previous;
  }
});

test("client session sends client.hello as its first frame", async () => {
  const previous = globalThis.WebSocket;
  const sent: Record<string, unknown>[] = [];
  globalThis.WebSocket = fakeWebSocket(sent, (message) =>
    message.type === "client.hello"
      ? {
          type: "session.opened",
          protocolVersion: "dryv.client-session/v1alpha1",
          sessionId: "session-1",
          heartbeat: { intervalSeconds: 20, timeoutSeconds: 60 },
        }
      : null,
  );
  try {
    const session = await DryvClientSession.connect("http://127.0.0.1:8750");
    expect(sent.map((message) => message.type)).toEqual(["client.hello"]);
    await session.close();
  } finally {
    globalThis.WebSocket = previous;
  }
});
