import { afterEach, describe, expect, test } from "bun:test";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { LineDecoder, RpcClient, RpcError, RpcErrorCode, defineEvent, defineMethod, encodeMessage } from "@dryvcode/jsonrpc-runtime";
import { FIXTURE_TOKEN, runTranscript, serveSocket, type MockHandler, type Transcript } from "@dryvcode/jsonrpc-runtime/testing";

const handlers: Record<string, MockHandler> = {
  "math.add": (params) => ({ sum: Number(params.a) + Number(params.b) }),
  "math.fail": () => {
    throw new RpcError(RpcErrorCode.Failure, "not found", { failure: "user_not_found", payload: "u1" });
  },
  "math.slow": (_params, context) =>
    new Promise((resolve) => {
      context.signal.addEventListener("abort", () => resolve(null));
      setTimeout(() => resolve({ done: true }), 5000).unref();
    }),
  "math.touch": (_params, context) => {
    context.emit("math.Touched", { id: "u1" });
    return null;
  },
  "math.work": (_params, context) => {
    context.progress({ message: "copying", done: 1, total: 2 });
    context.progress({ done: 2, total: 2 });
    return null;
  },
};

describe("framing", () => {
  test("a message is one line", () => {
    expect(encodeMessage({ a: "x\ny" })).toBe('{"a":"x\\ny"}\n');
  });
  test("lines split across chunks and CRLF are reassembled", () => {
    const decoder = new LineDecoder();
    expect(decoder.push('{"a":1}\r\n{"b"')).toEqual(['{"a":1}']);
    expect(decoder.push(":2}\n\n")).toEqual(['{"b":2}']);
  });
  test("multi-byte characters split across chunks survive", () => {
    const decoder = new LineDecoder();
    const bytes = new TextEncoder().encode('{"t":"é"}\n');
    expect(decoder.push(bytes.slice(0, 7))).toEqual([]);
    expect(decoder.push(bytes.slice(7))).toEqual(['{"t":"é"}']);
  });
  test("an oversized line fails", () => {
    expect(() => new LineDecoder(8).push("x".repeat(20))).toThrow();
  });
});

describe("shared conformance transcripts against the mock daemon", () => {
  const dir = join(import.meta.dir, "../../transcripts");
  for (const file of readdirSync(dir).filter((name) => name.endsWith(".json"))) {
    test(file, async () => {
      const transcript = JSON.parse(readFileSync(join(dir, file), "utf8")) as Transcript;
      expect(await runTranscript(transcript)).toBeUndefined();
    });
  }
});

describe("client over a local socket", () => {
  const cleanups: (() => void)[] = [];
  afterEach(() => {
    for (const cleanup of cleanups.splice(0)) cleanup();
  });

  async function connect(token?: string): Promise<RpcClient> {
    const dir = mkdtempSync(join(tmpdir(), "dryv-rpc-"));
    const path = join(dir, "d.sock");
    const server = await serveSocket(path, { handlers, token: "secret" });
    const client = await RpcClient.socket(path, token === undefined ? {} : { token });
    cleanups.push(() => {
      void client.close();
      server.close();
      rmSync(dir, { recursive: true, force: true });
    });
    return client;
  }

  test("handshake and typed call", async () => {
    const client = await connect("secret");
    const info = await client.initialize();
    expect(info.daemon_version).toBe("0.1.0");
    expect(info.capabilities).toMatchObject({ events: true, cancel: true });
    const add = defineMethod<{ a: number; b: number }, { sum: number }>("math.add");
    expect(await client.call(add, { a: 2, b: 3 })).toEqual({ sum: 5 });
  });

  test("a bad token is unauthorized and the session closes", async () => {
    const client = await connect("wrong");
    await expect(client.initialize()).rejects.toMatchObject({ code: RpcErrorCode.Unauthorized });
  });

  test("a request before initialize is not initialized", async () => {
    const client = await connect("secret");
    await expect(client.call("math.add", { a: 1, b: 1 })).rejects.toMatchObject({ code: RpcErrorCode.NotInitialized });
  });

  test("agent methods are not available", async () => {
    const client = await connect("secret");
    await client.initialize();
    await expect(client.call("agent.run", {})).rejects.toMatchObject({ code: RpcErrorCode.NotAvailable });
  });

  test("failures become RpcError with failure code and payload", async () => {
    const client = await connect("secret");
    await client.initialize();
    const error = await client.call("math.fail", {}).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(RpcError);
    expect((error as RpcError).code).toBe(RpcErrorCode.Failure);
    expect((error as RpcError).is("user_not_found")).toBe(true);
    expect((error as RpcError).payload).toBe("u1");
  });

  test("concurrent calls correlate by id", async () => {
    const client = await connect("secret");
    await client.initialize();
    const results = await Promise.all([1, 2, 3, 4].map((n) => client.call<unknown, { sum: number }>("math.add", { a: n, b: n })));
    expect(results.map((r) => r.sum)).toEqual([2, 4, 6, 8]);
  });

  test("events reach subscribers by params.event, and unsubscribe stops them", async () => {
    const client = await connect("secret");
    await client.initialize();
    const touched = defineEvent<{ id: string }>("math.Touched");
    const seen: string[] = [];
    const all: string[] = [];
    client.subscribeAll((event) => all.push(event));
    const off = client.subscribe(touched, (payload) => seen.push(payload.id));
    await client.call("math.touch", {});
    off();
    await client.call("math.touch", {});
    expect(seen).toEqual(["u1"]);
    expect(all).toEqual(["math.Touched", "math.Touched"]);
  });

  test("progress notifications reach the call that owns them", async () => {
    const client = await connect("secret");
    await client.initialize();
    const seen: unknown[] = [];
    await client.call("math.work", {}, { onProgress: (p) => seen.push(p) });
    expect(seen).toEqual([{ message: "copying", done: 1, total: 2 }, { done: 2, total: 2 }]);
  });

  test("aborting a call cancels it on both sides", async () => {
    const client = await connect("secret");
    await client.initialize();
    const controller = new AbortController();
    const pending = client.call("math.slow", {}, { signal: controller.signal });
    setTimeout(() => controller.abort(), 10);
    await expect(pending).rejects.toMatchObject({ code: RpcErrorCode.Cancelled });
  });

  test("a timeout rejects", async () => {
    const client = await connect("secret");
    await client.initialize();
    await expect(client.call("math.slow", {}, { timeoutMs: 20 })).rejects.toMatchObject({ code: RpcErrorCode.Timeout });
  });

  test("closing rejects pending calls and later calls", async () => {
    const client = await connect("secret");
    await client.initialize();
    const pending = client.call("math.slow", {});
    await client.close();
    await expect(pending).rejects.toMatchObject({ code: RpcErrorCode.ConnectionClosed });
    await expect(client.call("math.add", {})).rejects.toBeInstanceOf(RpcError);
  });
});

describe("client over stdio", () => {
  test("spawns a daemon, talks to it and shuts it down", async () => {
    const client = RpcClient.stdio({
      command: process.execPath,
      args: [join(import.meta.dir, "mock-daemon.ts")],
      token: FIXTURE_TOKEN,
    });
    const info = await client.initialize();
    expect(info.protocol_version).toBe("1");
    expect(await client.call("system.ping")).toBeNull();
    const closed = new Promise<void>((resolve) => client.onClose(() => resolve()));
    await client.close();
    await closed;
  });

  test("a missing executable rejects calls", async () => {
    const client = RpcClient.stdio({ command: "/nonexistent/dryv-daemon" });
    await expect(client.initialize()).rejects.toMatchObject({ code: RpcErrorCode.ConnectionClosed });
  });
});
