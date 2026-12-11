import { createHash, randomUUID } from "node:crypto";

import { sleep, spawnProcess } from "#root/src/platform/process.js";
import type { DryvServerEntry, ServerDiagnostic } from "./server.ts";

const TEMPLATE_PROTOCOL_VERSION = "dryv.templates/v1alpha1";

export interface TemplateServerDoctorResult {
  readonly server: DryvServerEntry;
  readonly discovery: Record<string, unknown> | null;
  readonly diagnostics: readonly ServerDiagnostic[];
}

export interface TemplateServerConformanceResult
  extends TemplateServerDoctorResult {
  readonly sessionId: string | null;
  readonly analysisIdentity: unknown;
  readonly rendered: string | null;
  readonly repeated: string | null;
}

export interface TemplateServerRuntimeCheck<
  T extends TemplateServerDoctorResult,
> {
  readonly result: T;
  readonly launched: boolean;
}

function digest(content: string): string {
  return `sha256:${createHash("sha256").update(content).digest("hex")}`;
}

async function json(
  url: string,
  init?: RequestInit,
): Promise<Record<string, unknown>> {
  const response = await fetch(url, init);
  const text = await response.text();
  if (!response.ok)
    throw new Error(
      `${url} returned HTTP ${response.status}${text ? `: ${text}` : ""}`,
    );
  const data = JSON.parse(text) as unknown;
  if (data === null || typeof data !== "object" || Array.isArray(data)) {
    throw new Error(`${url} did not return a JSON object`);
  }
  return data as Record<string, unknown>;
}

function snapshot(
  server: DryvServerEntry,
  content: string,
  dependency: string,
): Record<string, unknown> {
  return {
    version: TEMPLATE_PROTOCOL_VERSION,
    vocabulary: "dryv.context/v1alpha1",
    provider: {
      name: server.name,
      version: "0.0.0",
      analysis: true,
      strict: true,
      hermetic: true,
      helpers_version: "conformance",
    },
    configuration: {
      no_escape: false,
      autoescape: false,
      trim_blocks: false,
      lstrip_blocks: false,
      keep_trailing_newline: false,
      output_escape: "none",
    },
    root: "root",
    resources: [
      { source: "root", content, digest: digest(content) },
      { source: "shared", content: dependency, digest: digest(dependency) },
    ],
  };
}

function templateFor(name: string): {
  readonly content: string;
  readonly dependency: string;
} {
  if (name === "handlebars" || name === "mustache") {
    return {
      content: "{{file.symbol}} {{> shared}}",
      dependency: "{{schema.name.pascal}}",
    };
  }
  if (name === "liquid") {
    return {
      content: "{{ file.symbol }} {% include 'shared' %}",
      dependency: "{{ schema.name.pascal }}",
    };
  }
  return {
    content: "{{ file.symbol }} {% include 'shared' %}",
    dependency: "{{ schema.name.pascal }}",
  };
}

function issue(
  server: DryvServerEntry,
  code: string,
  message: string,
  path: string,
): ServerDiagnostic {
  return {
    code,
    severity: "error",
    message: `${server.name}: ${message}`,
    path,
  };
}

export async function doctorTemplateServer(
  server: DryvServerEntry,
  manifestPath: string,
): Promise<TemplateServerDoctorResult> {
  const diagnostics: ServerDiagnostic[] = [];
  let discovery: Record<string, unknown> | null = null;
  try {
    discovery = await json(server.url);
    if (discovery.name !== server.name) {
      diagnostics.push(
        issue(
          server,
          "template-server.identity_mismatch",
          `live server reports ${String(discovery.name)}`,
          manifestPath,
        ),
      );
    }
    if (discovery.protocolVersion !== TEMPLATE_PROTOCOL_VERSION) {
      diagnostics.push(
        issue(
          server,
          "template-server.protocol_mismatch",
          `protocol is ${String(discovery.protocolVersion)}`,
          manifestPath,
        ),
      );
    }
    if (discovery.ready !== true) {
      diagnostics.push(
        issue(
          server,
          "template-server.not_ready",
          "server is not ready",
          manifestPath,
        ),
      );
    }
    const capabilities = Array.isArray(discovery.capabilities)
      ? discovery.capabilities
      : [];
    for (const capability of [
      "analysis.v1alpha1",
      "render.snapshot.strict",
      "render.hermetic",
    ] as const) {
      if (!capabilities.includes(capability)) {
        diagnostics.push(
          issue(
            server,
            "template-server.capability_missing",
            `required capability ${capability} is not advertised`,
            manifestPath,
          ),
        );
      }
    }
  } catch (error: unknown) {
    diagnostics.push(
      issue(
        server,
        "template-server.unreachable",
        error instanceof Error ? error.message : String(error),
        manifestPath,
      ),
    );
  }
  return { server, discovery, diagnostics: Object.freeze(diagnostics) };
}

async function openSession(server: DryvServerEntry): Promise<string> {
  const session = await json(new URL("/sessions", server.url).toString(), {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ clientId: `dryv-cli-${randomUUID()}` }),
  });
  if (
    typeof session.sessionId !== "string" ||
    session.sessionId.trim() === ""
  ) {
    throw new Error(
      "Template Server session response did not contain sessionId",
    );
  }
  return session.sessionId;
}

function socketUrl(server: DryvServerEntry): string {
  const url = new URL("/ws", server.url);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

function waitForOpen(socket: WebSocket): Promise<void> {
  return new Promise((resolve, reject) => {
    socket.addEventListener("open", () => resolve(), { once: true });
    socket.addEventListener(
      "error",
      () => reject(new Error("Template Server WebSocket failed to open")),
      { once: true },
    );
  });
}

function nextMessage(socket: WebSocket): Promise<Record<string, unknown>> {
  return new Promise((resolve, reject) => {
    socket.addEventListener(
      "message",
      (event) => {
        try {
          const data = typeof event.data === "string" ? event.data : "";
          const parsed = JSON.parse(data) as unknown;
          if (
            parsed === null ||
            typeof parsed !== "object" ||
            Array.isArray(parsed)
          ) {
            reject(
              new Error("Template Server WebSocket message was not an object"),
            );
            return;
          }
          resolve(parsed as Record<string, unknown>);
        } catch (error: unknown) {
          reject(error);
        }
      },
      { once: true },
    );
    socket.addEventListener(
      "error",
      () => reject(new Error("Template Server WebSocket failed")),
      { once: true },
    );
  });
}

async function exerciseSessionProtocol(
  server: DryvServerEntry,
  sessionId: string,
): Promise<string> {
  const socket = new WebSocket(socketUrl(server));
  try {
    await waitForOpen(socket);
    const clientId = `dryv-cli-${randomUUID()}`;
    socket.send(
      JSON.stringify({ type: "session.attach", clientId, sessionId }),
    );
    const attached = await nextMessage(socket);
    if (attached.type !== "session.attached")
      throw new Error("Template Server did not attach the session");
    socket.send(
      JSON.stringify({
        type: "template.put",
        templateId: "conformance",
        content: "Hello {{name}}!",
      }),
    );
    const ready = await nextMessage(socket);
    if (ready.type !== "template.ready")
      throw new Error("Template Server did not accept template upload");
    socket.send(
      JSON.stringify({
        type: "render.file",
        fileId: "conformance-file",
        templateId: "conformance",
        context: { name: "Ada" },
        configuration: {},
      }),
    );
    const started = await nextMessage(socket);
    const chunk = await nextMessage(socket);
    const completed = await nextMessage(socket);
    if (
      started.type !== "file.started" ||
      chunk.type !== "file.chunk" ||
      completed.type !== "file.completed"
    ) {
      throw new Error(
        "Template Server did not render uploaded template through session protocol",
      );
    }
    const content = chunk.content;
    if (typeof content !== "string")
      throw new Error(
        "Template Server file chunk did not contain text content",
      );
    socket.send(JSON.stringify({ type: "session.close", clientId, sessionId }));
    await nextMessage(socket).catch(() => undefined);
    return content;
  } finally {
    socket.close();
  }
}

async function renderSnapshot(
  server: DryvServerEntry,
  snap: Record<string, unknown>,
  identityValue: unknown,
  context: unknown,
): Promise<Record<string, unknown>> {
  return await json(new URL("/render", server.url).toString(), {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      request_id: `conformance-${randomUUID()}`,
      snapshot: snap,
      identity: identityValue,
      context,
    }),
  });
}

export async function testTemplateServerConformance(
  server: DryvServerEntry,
  manifestPath: string,
): Promise<TemplateServerConformanceResult> {
  const base = await doctorTemplateServer(server, manifestPath);
  const diagnostics = [...base.diagnostics];
  let sessionId: string | null = null;
  let analysisIdentity: unknown = null;
  let rendered: string | null = null;
  let repeated: string | null = null;
  if (diagnostics.length === 0) {
    try {
      sessionId = await openSession(server);
      const sessionRendered = await exerciseSessionProtocol(server, sessionId);
      if (sessionRendered !== "Hello Ada!") {
        diagnostics.push(
          issue(
            server,
            "template-server.session_render_mismatch",
            "uploaded template rendered unexpected content",
            manifestPath,
          ),
        );
      }
      const template = templateFor(server.name);
      const snap = snapshot(server, template.content, template.dependency);
      const first = await json(new URL("/analysis", server.url).toString(), {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ snapshot: snap }),
      });
      const second = await json(new URL("/analysis", server.url).toString(), {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ snapshot: snap }),
      });
      if (
        JSON.stringify(first.requirements) !==
        JSON.stringify(second.requirements)
      ) {
        diagnostics.push(
          issue(
            server,
            "template-server.analysis_nondeterministic",
            "analysis requirements changed between identical requests",
            manifestPath,
          ),
        );
      }
      analysisIdentity = first.identity;
      const result = await renderSnapshot(server, snap, analysisIdentity, {
        file: { symbol: "UserDto" },
        schema: { name: { pascal: "User" } },
      });
      const result2 = await renderSnapshot(server, snap, analysisIdentity, {
        file: { symbol: "UserDto" },
        schema: { name: { pascal: "User" } },
      });
      rendered = typeof result.content === "string" ? result.content : null;
      repeated = typeof result2.content === "string" ? result2.content : null;
      if (rendered !== repeated) {
        diagnostics.push(
          issue(
            server,
            "template-server.render_nondeterministic",
            "rendered output changed between identical requests",
            manifestPath,
          ),
        );
      }
      try {
        await renderSnapshot(server, snap, analysisIdentity, {});
        diagnostics.push(
          issue(
            server,
            "template-server.strict_missing_context",
            "missing context rendered successfully",
            manifestPath,
          ),
        );
      } catch {
        // Expected: strict renderers must reject missing context.
      }
      try {
        await renderSnapshot(server, snap, { digest: "stale" }, {});
        diagnostics.push(
          issue(
            server,
            "template-server.identity_not_enforced",
            "render accepted a stale analysis identity",
            manifestPath,
          ),
        );
      } catch {
        // Expected: render identity must match analysis identity.
      }
    } catch (error: unknown) {
      diagnostics.push(
        issue(
          server,
          "template-server.conformance_failed",
          error instanceof Error ? error.message : String(error),
          manifestPath,
        ),
      );
    }
  }
  return {
    server,
    discovery: base.discovery,
    diagnostics: Object.freeze(diagnostics),
    sessionId,
    analysisIdentity,
    rendered,
    repeated,
  };
}

function unreachable(result: TemplateServerDoctorResult): boolean {
  return result.diagnostics.some(
    (diagnostic) => diagnostic.code === "template-server.unreachable",
  );
}

function withRuntimeDiagnostic<T extends TemplateServerDoctorResult>(
  result: T,
  diagnostic: ServerDiagnostic,
): T {
  return Object.freeze({
    ...result,
    diagnostics: Object.freeze([...result.diagnostics, diagnostic]),
  }) as T;
}

async function withOptionalLocalLaunch<T extends TemplateServerDoctorResult>(
  root: string,
  server: DryvServerEntry,
  manifestPath: string,
  launch: boolean,
  check: () => Promise<T>,
): Promise<TemplateServerRuntimeCheck<T>> {
  const initial = await check();
  if (!launch || !unreachable(initial)) {
    return { result: initial, launched: false };
  }
  if (server.command.length === 0) {
    return {
      result: withRuntimeDiagnostic(
        initial,
        issue(
          server,
          "template-server.launch_command_missing",
          "--launch was requested but the manifest does not declare command",
          manifestPath,
        ),
      ),
      launched: false,
    };
  }

  const child = spawnProcess(server.command, {
    cwd: root,
    stdin: "ignore",
    stdout: "ignore",
    stderr: "ignore",
  });
  let exitCode: number | null = null;
  let launchError: string | null = null;
  void child.exited.then(
    (code) => {
      exitCode = code;
    },
    (error: unknown) => {
      launchError = error instanceof Error ? error.message : String(error);
    },
  );

  try {
    for (let attempt = 0; attempt < 50; attempt += 1) {
      await sleep(100);
      const readiness = await doctorTemplateServer(server, manifestPath);
      if (!unreachable(readiness)) {
        return { result: await check(), launched: true };
      }
      if (launchError !== null || exitCode !== null) {
        const detail =
          launchError ?? `process exited with code ${String(exitCode)}`;
        return {
          result: withRuntimeDiagnostic(
            initial,
            issue(
              server,
              "template-server.launch_failed",
              detail,
              manifestPath,
            ),
          ),
          launched: true,
        };
      }
    }
    return {
      result: withRuntimeDiagnostic(
        initial,
        issue(
          server,
          "template-server.launch_timeout",
          "declared command did not make the Template Server reachable within 5 seconds",
          manifestPath,
        ),
      ),
      launched: true,
    };
  } finally {
    child.kill();
  }
}

export async function doctorTemplateServerRuntime(
  root: string,
  server: DryvServerEntry,
  manifestPath: string,
  launch: boolean,
): Promise<TemplateServerRuntimeCheck<TemplateServerDoctorResult>> {
  return await withOptionalLocalLaunch(
    root,
    server,
    manifestPath,
    launch,
    async () => await doctorTemplateServer(server, manifestPath),
  );
}

export async function testTemplateServerRuntime(
  root: string,
  server: DryvServerEntry,
  manifestPath: string,
  launch: boolean,
): Promise<TemplateServerRuntimeCheck<TemplateServerConformanceResult>> {
  return await withOptionalLocalLaunch(
    root,
    server,
    manifestPath,
    launch,
    async () => await testTemplateServerConformance(server, manifestPath),
  );
}
