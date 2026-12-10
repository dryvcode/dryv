import { expect, test } from "bun:test";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import {
  buildServerManifest,
  parseServerManifestText,
  parseTemplateServerEndpoint,
  planServerSetup,
  resolveApiUrl,
} from "#root/src/workspace/server.js";
import { testTemplateServerConformance } from "#root/src/workspace/template-server.js";

test("server manifest setup writes only explicit server endpoints", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-server-"));
  try {
    await writeFile(
      path.join(root, "dryv.yaml"),
      "version: dryv/v1alpha1\nbuild: {cache: reuse}\n",
    );
    const change = await planServerSetup({
      root,
      output: "dryv.yaml",
      apiName: "local",
      apiUrl: "http://127.0.0.1:8750",
      templates: [
        parseTemplateServerEndpoint("jinja=http://127.0.0.1:8765"),
        parseTemplateServerEndpoint("handlebars=http://127.0.0.1:8766"),
      ],
    });

    expect(change.exists).toBe(true);
    expect(change.content).toContain("version: dryv/v1alpha1");
    expect(change.content).toContain("api: http://127.0.0.1:8750");
    expect(change.content).toContain("handlebars:");
    expect(change.content).toContain("jinja:");
    expect(change.content).toContain("cache: reuse");
    expect(change.content).not.toContain("apiVersion:");
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("server manifest generation is deterministic for template order", () => {
  const first = buildServerManifest({
    apiName: "local",
    apiUrl: "https://dryv.example.com",
    templates: [
      { name: "jinja", url: "https://jinja.example.com" },
      { name: "handlebars", url: "https://hbs.example.com" },
    ],
  });
  const second = buildServerManifest({
    apiName: "local",
    apiUrl: "https://dryv.example.com/",
    templates: [
      { name: "handlebars", url: "https://hbs.example.com/" },
      { name: "jinja", url: "https://jinja.example.com/" },
    ],
  });

  expect(first).toBe(second);
});

test("server manifest rejects launch commands on API server entries", () => {
  expect(() =>
    parseServerManifestText(
      `
apiVersion: dryv.server/v1alpha1
servers:
  - kind: DRYV_API_SERVER
    name: local
    url: http://127.0.0.1:8750
    command: [dryv-api, serve]
`,
      "dryv.server.yaml",
    ),
  ).toThrow("command is only valid for TEMPLATE_SERVER");
});

test("server template endpoints reject ambiguous values", () => {
  expect(() => parseTemplateServerEndpoint("jinja")).toThrow(
    "--template must use name=https://host",
  );
  expect(() => parseTemplateServerEndpoint("jinja=file:///tmp/server")).toThrow(
    "must use http or https",
  );
});

test("API resolution preserves explicit project and default provenance", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "dryv-server-resolution-"));
  try {
    expect(
      await resolveApiUrl(
        root,
        "http://127.0.0.1:9000",
        "http://127.0.0.1:8750",
        true,
      ),
    ).toMatchObject({
      source: "explicit",
      url: "http://127.0.0.1:9000",
    });
    expect(
      await resolveApiUrl(
        root,
        "http://127.0.0.1:8750",
        "http://127.0.0.1:8750",
        false,
      ),
    ).toMatchObject({
      source: "default",
      url: "http://127.0.0.1:8750",
    });
    await writeFile(
      path.join(root, "dryv.yaml"),
      "version: dryv/v1alpha1\nservers: { api: http://127.0.0.1:9900 }\n",
    );
    expect(
      await resolveApiUrl(
        root,
        "http://127.0.0.1:8750",
        "http://127.0.0.1:8750",
        false,
      ),
    ).toMatchObject({
      source: "project",
      url: "http://127.0.0.1:9900",
      manifestPath: path.join(root, "dryv.yaml"),
    });
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("template server conformance exercises protocol beyond discovery", async () => {
  let uploaded = false;
  let analysed = 0;
  let rendered = 0;
  const originalFetch = globalThis.fetch;
  const originalWebSocket = globalThis.WebSocket;
  class FakeWebSocket extends EventTarget {
    constructor(_url: string) {
      super();
      queueMicrotask(() => this.dispatchEvent(new Event("open")));
    }

    send(raw: string): void {
      const message = JSON.parse(raw) as Record<string, unknown>;
      const replies: Record<string, unknown>[] = [];
      if (message.type === "session.attach")
        replies.push({
          type: "session.attached",
          sessionId: message.sessionId,
        });
      else if (message.type === "template.put") {
        uploaded = true;
        replies.push({
          type: "template.ready",
          templateId: message.templateId,
        });
      } else if (message.type === "render.file") {
        replies.push(
          { type: "file.started", fileId: message.fileId },
          { type: "file.chunk", fileId: message.fileId, content: "Hello Ada!" },
          { type: "file.completed", fileId: message.fileId },
        );
      } else if (message.type === "session.close") {
        replies.push({ type: "session.closed", sessionId: message.sessionId });
      }
      for (const reply of replies) {
        setTimeout(
          () =>
            this.dispatchEvent(
              new MessageEvent("message", { data: JSON.stringify(reply) }),
            ),
          0,
        );
      }
    }

    close(): void {}
  }
  globalThis.WebSocket = FakeWebSocket as unknown as typeof WebSocket;
  globalThis.fetch = (async (
    input: RequestInfo | URL,
    init?: RequestInit,
  ): Promise<Response> => {
    const url = new URL(String(input));
    if (url.pathname === "/") {
      return Response.json({
        kind: "TEMPLATE_SERVER",
        name: "handlebars",
        version: "0.0.0",
        protocolVersion: "dryv.templates/v1alpha1",
        ready: true,
        url: "http://template.test",
        websocketUrl: "ws://template.test/ws",
        sessionUrl: "http://template.test/sessions",
        capabilities: [
          "analysis.v1alpha1",
          "render.snapshot.strict",
          "render.hermetic",
          "template.upload",
          "render.file",
        ],
      });
    }
    if (url.pathname === "/sessions" && init?.method === "POST")
      return Response.json({ sessionId: "session-1" }, { status: 201 });
    if (url.pathname === "/analysis" && init?.method === "POST") {
      analysed += 1;
      return Response.json({
        identity: { digest: "identity-1" },
        requirements: { exact: [{ path: "file.symbol" }], subtree: [] },
        dependencies: [{ source: "shared" }],
        diagnostics: [],
      });
    }
    if (url.pathname === "/render" && init?.method === "POST") {
      const data = JSON.parse(String(init.body)) as {
        identity?: { digest?: string };
        context?: Record<string, unknown>;
      };
      if (data.identity?.digest !== "identity-1")
        return new Response("stale", { status: 400 });
      if (!data.context || !("file" in data.context))
        return new Response("missing", { status: 400 });
      rendered += 1;
      return Response.json({ content: "UserDto User" });
    }
    return new Response("not found", { status: 404 });
  }) as typeof fetch;
  try {
    const result = await testTemplateServerConformance(
      {
        kind: "TEMPLATE_SERVER",
        name: "handlebars",
        url: "http://template.test",
        command: [],
      },
      "dryv.server.yaml",
    );
    expect(result.diagnostics).toEqual([]);
    expect(uploaded).toBe(true);
    expect(analysed).toBe(2);
    expect(rendered).toBe(2);
  } finally {
    globalThis.fetch = originalFetch;
    globalThis.WebSocket = originalWebSocket;
  }
});
