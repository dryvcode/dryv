import { expect, test } from "bun:test";

import WebSocket from "ws";

import { createApp } from "#root/src/server/app.js";
import { SessionStore } from "#root/src/server/sessions/store.js";

type Message = Record<string, unknown>;

class MessageQueue {
  readonly #messages: Message[] = [];
  readonly #waiters: Array<(message: Message) => void> = [];

  constructor(socket: WebSocket) {
    socket.on("message", (data, isBinary) => {
      if (isBinary) return;
      const message = JSON.parse(data.toString("utf8")) as Message;
      const waiter = this.#waiters.shift();
      if (waiter === undefined) this.#messages.push(message);
      else waiter(message);
    });
  }

  next(): Promise<Message> {
    const message = this.#messages.shift();
    if (message !== undefined) return Promise.resolve(message);
    return new Promise((resolve) => this.#waiters.push(resolve));
  }
}

function waitOpen(socket: WebSocket): Promise<void> {
  return new Promise((resolve, reject) => {
    socket.once("open", resolve);
    socket.once("error", reject);
  });
}

function waitClose(socket: WebSocket): Promise<void> {
  return new Promise((resolve) => {
    const poll = (): void => {
      if (socket.readyState === WebSocket.CLOSED) {
        resolve();
        return;
      }
      setTimeout(poll, 10);
    };
    poll();
  });
}

async function forceClose(socket: WebSocket): Promise<void> {
  if (socket.readyState === WebSocket.CLOSED) return;
  const closed = waitClose(socket);
  socket.terminate();
  await closed;
}

async function openAttachedSession(clientId: string) {
  const store = new SessionStore();
  const app = await createApp({ store });
  await app.listen({ host: "127.0.0.1", port: 0 });

  const address = app.server.address();
  if (address === null || typeof address === "string") {
    await app.close();
    throw new TypeError("Fastify did not expose a TCP address");
  }
  const baseUrl = `http://127.0.0.1:${address.port}`;
  const response = await fetch(`${baseUrl}/sessions`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ clientId }),
  });
  if (response.status !== 201) {
    await app.close();
    throw new Error(`session creation returned HTTP ${response.status}`);
  }
  const session = (await response.json()) as Record<string, unknown>;
  const sessionId = session.sessionId;
  if (typeof sessionId !== "string") {
    await app.close();
    throw new TypeError("sessionId must be a string");
  }

  const socket = new WebSocket(`ws://127.0.0.1:${address.port}/ws`);
  const messages = new MessageQueue(socket);
  await waitOpen(socket);
  socket.send(JSON.stringify({ type: "session.attach", clientId, sessionId }));
  expect(await messages.next()).toEqual({
    type: "session.attached",
    sessionId,
  });

  return { app, store, socket, messages, clientId, sessionId };
}

async function closeAttachedSession(
  runtime: Awaited<ReturnType<typeof openAttachedSession>>,
): Promise<void> {
  if (runtime.socket.readyState !== WebSocket.CLOSED) {
    const closed = waitClose(runtime.socket);
    runtime.socket.send(
      JSON.stringify({
        type: "session.close",
        clientId: runtime.clientId,
        sessionId: runtime.sessionId,
      }),
    );
    expect(await runtime.messages.next()).toEqual({
      type: "session.closed",
      sessionId: runtime.sessionId,
    });
    await closed;
  }
  expect(runtime.store.size).toBe(0);
}

test("real HTTP and WebSocket lifecycle renders and cleans session state", async () => {
  const store = new SessionStore();
  const app = await createApp({ store });
  await app.listen({ host: "127.0.0.1", port: 0 });

  let socket: WebSocket | undefined;
  try {
    const address = app.server.address();
    expect(address).toBeTruthy();
    if (address === null || typeof address === "string") {
      throw new TypeError("Fastify did not expose a TCP address");
    }
    const baseUrl = `http://127.0.0.1:${address.port}`;

    const discoveryResponse = await fetch(`${baseUrl}/`);
    expect(discoveryResponse.status).toBe(200);
    const discovery = (await discoveryResponse.json()) as Record<
      string,
      unknown
    >;
    expect(discovery.kind).toBe("TEMPLATE_SERVER");
    expect(discovery.name).toBe("liquid");
    expect(discovery.protocolVersion).toBe("dryv.templates/v1alpha1");
    expect(discovery.capabilities).toEqual([
      "analysis.v1alpha1",
      "render.snapshot.strict",
      "render.hermetic",
      "template.upload",
      "render.file",
      "stream.output",
      "session.state",
    ]);

    const sessionResponse = await fetch(`${baseUrl}/sessions`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ clientId: "test-client" }),
    });
    expect(sessionResponse.status).toBe(201);
    const session = (await sessionResponse.json()) as Record<string, unknown>;
    const sessionId = session.sessionId;
    expect(typeof sessionId).toBe("string");
    if (typeof sessionId !== "string") {
      throw new TypeError("sessionId must be a string");
    }
    expect(store.size).toBe(1);

    socket = new WebSocket(`ws://127.0.0.1:${address.port}/ws`);
    const messages = new MessageQueue(socket);
    await waitOpen(socket);

    socket.send(
      JSON.stringify({
        type: "session.attach",
        clientId: "test-client",
        sessionId,
      }),
    );
    expect(await messages.next()).toEqual({
      type: "session.attached",
      sessionId,
    });

    socket.send(
      JSON.stringify({
        type: "template.put",
        templateId: "greeting",
        content: "Hello {{ name | upcase }}!",
      }),
    );
    expect(await messages.next()).toEqual({
      type: "template.ready",
      templateId: "greeting",
    });

    socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "file-1",
        templateId: "greeting",
        context: { name: "Ada" },
        configuration: {},
      }),
    );
    expect(await messages.next()).toEqual({
      type: "file.started",
      fileId: "file-1",
    });
    expect(await messages.next()).toEqual({
      type: "file.chunk",
      fileId: "file-1",
      content: "Hello ADA!",
    });
    expect(await messages.next()).toEqual({
      type: "file.completed",
      fileId: "file-1",
    });

    const closed = waitClose(socket);
    socket.send(
      JSON.stringify({
        type: "session.close",
        clientId: "test-client",
        sessionId,
      }),
    );
    expect(await messages.next()).toEqual({
      type: "session.closed",
      sessionId,
    });
    expect(store.size).toBe(0);
    await closed;
  } finally {
    if (socket !== undefined) await forceClose(socket);
    await app.close();
  }
});

test("unknown template is reported as a file-local protocol failure", async () => {
  const runtime = await openAttachedSession("missing-template-client");
  try {
    runtime.socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "missing-template",
        templateId: "missing",
        context: {},
        configuration: {},
      }),
    );
    expect(await runtime.messages.next()).toEqual({
      type: "file.failed",
      fileId: "missing-template",
      message: 'unknown templateId "missing"',
    });
    await closeAttachedSession(runtime);
  } finally {
    await forceClose(runtime.socket);
    await runtime.app.close();
  }
});

test("renderer failure is reported without closing the session", async () => {
  const runtime = await openAttachedSession("invalid-render-client");
  try {
    runtime.socket.send(
      JSON.stringify({
        type: "template.put",
        templateId: "greeting",
        content: "Hello {{ name }}!",
      }),
    );
    expect(await runtime.messages.next()).toEqual({
      type: "template.ready",
      templateId: "greeting",
    });

    runtime.socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "invalid-config",
        templateId: "greeting",
        context: { name: "Ada" },
        configuration: { hiddenMagic: true },
      }),
    );
    expect(await runtime.messages.next()).toEqual({
      type: "file.started",
      fileId: "invalid-config",
    });
    const failure = await runtime.messages.next();
    expect(failure.type).toBe("file.failed");
    expect(failure.fileId).toBe("invalid-config");
    expect(String(failure.message)).toContain(
      "unsupported Liquid configuration",
    );

    runtime.socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "valid-after-failure",
        templateId: "greeting",
        context: { name: "Grace" },
        configuration: {},
      }),
    );
    expect(await runtime.messages.next()).toEqual({
      type: "file.started",
      fileId: "valid-after-failure",
    });
    expect(await runtime.messages.next()).toEqual({
      type: "file.chunk",
      fileId: "valid-after-failure",
      content: "Hello Grace!",
    });
    expect(await runtime.messages.next()).toEqual({
      type: "file.completed",
      fileId: "valid-after-failure",
    });

    await closeAttachedSession(runtime);
  } finally {
    await forceClose(runtime.socket);
    await runtime.app.close();
  }
});

test("sessions isolate templates with the same template id", async () => {
  const first = await openAttachedSession("first-client");
  const second = await openAttachedSession("second-client");
  try {
    first.socket.send(
      JSON.stringify({
        type: "template.put",
        templateId: "same",
        content: "first {{ value }}",
      }),
    );
    second.socket.send(
      JSON.stringify({
        type: "template.put",
        templateId: "same",
        content: "second {{ value }}",
      }),
    );
    expect(await first.messages.next()).toEqual({
      type: "template.ready",
      templateId: "same",
    });
    expect(await second.messages.next()).toEqual({
      type: "template.ready",
      templateId: "same",
    });

    first.socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "first-file",
        templateId: "same",
        context: { value: "A" },
        configuration: {},
      }),
    );
    expect(await first.messages.next()).toEqual({
      type: "file.started",
      fileId: "first-file",
    });
    expect(await first.messages.next()).toEqual({
      type: "file.chunk",
      fileId: "first-file",
      content: "first A",
    });
    expect(await first.messages.next()).toEqual({
      type: "file.completed",
      fileId: "first-file",
    });

    second.socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "second-file",
        templateId: "same",
        context: { value: "B" },
        configuration: {},
      }),
    );
    expect(await second.messages.next()).toEqual({
      type: "file.started",
      fileId: "second-file",
    });
    expect(await second.messages.next()).toEqual({
      type: "file.chunk",
      fileId: "second-file",
      content: "second B",
    });
    expect(await second.messages.next()).toEqual({
      type: "file.completed",
      fileId: "second-file",
    });

    await closeAttachedSession(first);
    await closeAttachedSession(second);
  } finally {
    await forceClose(first.socket);
    await forceClose(second.socket);
    await first.app.close();
    await second.app.close();
  }
});
