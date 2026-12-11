import { expect, test } from "bun:test";

import { describeProbe, probeEngine } from "#root/src/engine/probe.js";
import { ensureEngine } from "#root/src/engine/throwaway.js";

test("a server that is not a Dryv Engine is named as such, and is never replaced", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response("Request limit exceeded", { status: 429 }),
  });
  try {
    const url = `http://127.0.0.1:${server.port}`;
    const probe = await probeEngine(url);
    expect(probe.state).toBe("other");
    expect(describeProbe(url, probe)).toContain(
      "does not look like a Dryv Engine",
    );
    await expect(ensureEngine(url, true)).rejects.toThrow(
      "does not look like a Dryv Engine",
    );
  } finally {
    await server.stop(true);
  }
});

test("a caller-provided URL with nothing listening is an error, not a started Engine", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response(""),
  });
  const url = `http://127.0.0.1:${server.port}`;
  await server.stop(true);
  await expect(ensureEngine(url, true)).rejects.toThrow(
    "no local Engine is started",
  );
});

test("a Dryv Engine is recognised and sends no credentials", async () => {
  let authorization: string | null = "unset";
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: (request) => {
      authorization = request.headers.get("authorization");
      return Response.json({ kind: "DRYV_API", version: "9.9.9" });
    },
  });
  try {
    const probe = await probeEngine(`http://127.0.0.1:${server.port}`);
    expect(probe).toEqual({ state: "engine", version: "9.9.9" });
    expect(authorization).toBeNull();
  } finally {
    await server.stop(true);
  }
});

test("a server that accepts connections but answers slowly is busy: no second Engine, a bounded wait, a clear message", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: async () => {
      await Bun.sleep(5000);
      return Response.json({ kind: "DRYV_API" });
    },
  });
  try {
    const url = `http://127.0.0.1:${server.port}`;
    expect((await probeEngine(url)).state).toBe("busy");
    // The local default URL is never reached here: a busy server is reported, not replaced.
    await expect(ensureEngine(url, false, { waitMs: 100 })).rejects.toThrow(
      "is busy",
    );
  } finally {
    await server.stop(true);
  }
}, 15_000);

test("a busy Engine that recovers within the wait is used", async () => {
  let calls = 0;
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: async () => {
      calls += 1;
      if (calls <= 1) await Bun.sleep(3000);
      return Response.json({ kind: "DRYV_API", version: "1" });
    },
  });
  try {
    await ensureEngine(`http://127.0.0.1:${server.port}`, false, {
      waitMs: 20_000,
    });
  } finally {
    await server.stop(true);
  }
}, 30_000);

test("a refused connection is down, not busy", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response(""),
  });
  const url = `http://127.0.0.1:${server.port}`;
  await server.stop(true);
  const probe = await probeEngine(url);
  expect(probe.state).toBe("down");
});
