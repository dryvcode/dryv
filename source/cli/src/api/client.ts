import {
  type ApiGenerationEvent,
  type ApiServerInfo,
  GenerationCompleted,
  type GenerationEvidence,
  GenerationFailed,
} from "#root/src/contracts/api.js";
import type {
  ContextCatalog,
  ContextPathResult,
} from "#root/src/contracts/context.js";
import type {
  AuthorDeveloperResult,
  AuthorDeveloperTestResult,
  DeveloperWorkspaceFile,
  PackDeveloperRequestInput,
  PackDeveloperResult,
  PackDeveloperTestResult,
} from "#root/src/contracts/developer.js";
import type {
  AuthoringCompletionWire,
  PrepareRequestWire,
  PrepareResultWire,
} from "#root/src/contracts/environment.js";
import type {
  EngineRequest,
  PlanResult,
  ValidationResult,
} from "#root/src/contracts/foundation.js";
import { describeProbe, probeEngine } from "#root/src/engine/probe.js";
import { sleep } from "#root/src/platform/process.js";
import { contentDigest } from "#root/src/workspace/state.js";
import {
  parseContextCatalogText,
  parseContextPathResultText,
} from "./protocol/context.ts";
import {
  parseAuthorDeveloperResultText,
  parseAuthorDeveloperTestResultText,
  parsePackDeveloperResultText,
  parsePackDeveloperTestResultText,
} from "./protocol/developer.ts";
import {
  encodeEngineRequest,
  encodeGenerationStart,
} from "./protocol/encoding.ts";
import { parsePrepareResultText } from "./protocol/environment.ts";
import {
  parseApiErrorText,
  parseGenerationEventText,
  parsePlanResultText,
  parseServerInfoText,
  parseValidationResultText,
} from "./protocol/parsers.ts";

export interface DryvApiErrorOptions {
  readonly code?: string | null;
  readonly requestId?: string | null;
  readonly cause?: unknown;
}

export interface AuthoringBuildReference {
  readonly source?: string;
  readonly sessionId: string;
  readonly buildId: string;
}

export interface ApiActivityContext {
  readonly clientSessionId: string;
  readonly projectSessionId: string;
}

export class DryvApiError extends Error {
  readonly code: string | null;
  readonly requestId: string | null;

  constructor(message: string, options: DryvApiErrorOptions = {}) {
    super(
      message,
      options.cause === undefined ? undefined : { cause: options.cause },
    );
    this.name = "DryvApiError";
    this.code = options.code ?? null;
    this.requestId = options.requestId ?? null;
  }
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function normalizeBaseUrl(value: string): URL {
  const url = new URL(value);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new TypeError("Dryv API URL must use http or https");
  }
  url.pathname = url.pathname.replace(/\/+$/, "");
  return url;
}

function requireActivityText(value: string, field: string): void {
  if (typeof value !== "string" || value.trim() === "") {
    throw new TypeError(`${field} must be a non-empty string`);
  }
}

/**
 * The API splits events larger than a WebSocket message limit into ordered `message.part`
 * frames. Returns the complete event text, or undefined while parts are still arriving.
 */
function joinMessageParts(parts: string[], raw: string): string | undefined {
  if (
    !raw.startsWith('{"api_version"') ||
    !raw.includes('"type":"message.part"')
  )
    return raw;
  const frame = JSON.parse(raw) as {
    type?: unknown;
    index?: unknown;
    total?: unknown;
    data?: unknown;
  };
  if (frame.type !== "message.part") return raw;
  if (
    typeof frame.index !== "number" ||
    typeof frame.total !== "number" ||
    typeof frame.data !== "string"
  ) {
    throw new TypeError(
      "message.part requires numeric index and total and string data",
    );
  }
  if (frame.index !== parts.length)
    throw new TypeError(`message.part ${frame.index} arrived out of order`);
  parts.push(frame.data);
  if (parts.length < frame.total) return undefined;
  const joined = parts.join("");
  parts.length = 0;
  return joined;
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
    // The connection may have failed before WebSocket close became available.
  }
}

async function waitForSocketCapacity(socket: WebSocket): Promise<void> {
  while (socket.bufferedAmount > 1024 * 1024) {
    await sleep(5);
  }
}

function encodeDeveloperFile(file: DeveloperWorkspaceFile): object {
  if (file.kind === "text") {
    if (typeof file.content !== "string") {
      throw new TypeError(
        `text developer resource ${file.path} must contain text`,
      );
    }
    return { kind: "text", path: file.path, content: file.content };
  }
  if (!(file.content instanceof Uint8Array)) {
    throw new TypeError(
      `binary developer resource ${file.path} must contain bytes`,
    );
  }
  return {
    kind: "binary",
    path: file.path,
    content: Buffer.from(file.content).toString("base64"),
    encoding: "base64",
  };
}

function encodePackDeveloperRequest(
  request: PackDeveloperRequestInput,
): string {
  return JSON.stringify({
    request_id: request.requestId,
    workspace: {
      files: request.files.map(encodeDeveloperFile),
    },
    pack_root: request.packRoot ?? "pack",
    scenario: request.scenario ?? "complete",
  });
}

export interface AuthoredSourceBuildRef {
  readonly source: string;
  readonly buildId: string;
}

function sourceBuildQuery(
  sourceBuilds: readonly AuthoredSourceBuildRef[],
  source?: string,
): string {
  const parts = sourceBuilds.map(
    (entry) =>
      `source=${encodeURIComponent(`${entry.source}:${entry.buildId}`)}`,
  );
  if (source !== undefined)
    parts.unshift(`authoringSource=${encodeURIComponent(source)}`);
  return parts.length === 0 ? "" : `?${parts.join("&")}`;
}

function buildOperationPath(
  build: AuthoringBuildReference | null,
  operation: "validate" | "plan" | "generate",
  sourceBuilds: readonly AuthoredSourceBuildRef[] = [],
): string {
  if (build === null) return `/v1/${operation}`;
  return `/v1/builds/${encodeURIComponent(build.sessionId)}/${encodeURIComponent(build.buildId)}/${operation}${sourceBuildQuery(sourceBuilds, build.source)}`;
}

export interface DryvApiClientOptions {
  readonly timeoutMs?: number;
  readonly activity?: ApiActivityContext | null;
}

export class DryvApiClient {
  readonly baseUrl: URL;
  readonly timeoutMs: number;
  private activityContext: ApiActivityContext | null;

  constructor(baseUrl: string, options: DryvApiClientOptions = {}) {
    this.baseUrl = normalizeBaseUrl(baseUrl);
    this.timeoutMs = options.timeoutMs ?? 30_000;
    this.activityContext = null;
    if (options.activity !== undefined && options.activity !== null) {
      this.bindActivity(options.activity);
    }
  }

  bindActivity(context: ApiActivityContext): void {
    requireActivityText(context.clientSessionId, "clientSessionId");
    requireActivityText(context.projectSessionId, "projectSessionId");
    this.activityContext = {
      clientSessionId: context.clientSessionId,
      projectSessionId: context.projectSessionId,
    };
  }

  clearActivity(): void {
    this.activityContext = null;
  }

  async info(): Promise<ApiServerInfo> {
    const response = await this.request("GET", "/");
    return parseServerInfoText(await response.text());
  }

  async contextCatalog(): Promise<ContextCatalog> {
    const response = await this.request("GET", "/v1/context/catalog");
    return parseContextCatalogText(await response.text());
  }

  async contextPath(path: string): Promise<ContextPathResult> {
    const response = await this.request(
      "GET",
      `/v1/context/path?path=${encodeURIComponent(path)}`,
    );
    return parseContextPathResultText(await response.text());
  }

  async validatePackDeveloper(
    request: PackDeveloperRequestInput,
  ): Promise<PackDeveloperResult> {
    const response = await this.request(
      "POST",
      "/v1/developer/pack/validate",
      encodePackDeveloperRequest(request),
      false,
    );
    return parsePackDeveloperResultText(await response.text());
  }

  async testPackDeveloper(
    request: PackDeveloperRequestInput,
  ): Promise<PackDeveloperTestResult> {
    const response = await this.request(
      "POST",
      "/v1/developer/pack/test",
      encodePackDeveloperRequest(request),
      false,
    );
    return parsePackDeveloperTestResultText(await response.text());
  }

  async validateAuthorDeveloper(
    requestId: string,
    manifest: string,
  ): Promise<AuthorDeveloperResult> {
    const response = await this.request(
      "POST",
      "/v1/developer/author/validate",
      JSON.stringify({ request_id: requestId, manifest }),
      false,
    );
    return parseAuthorDeveloperResultText(await response.text());
  }

  async testAuthorDeveloper(
    sessionId: string,
    buildId: string,
    requestId: string,
    scenario = "complete",
  ): Promise<AuthorDeveloperTestResult> {
    const response = await this.request(
      "POST",
      `/v1/developer/author/test/${encodeURIComponent(sessionId)}/${encodeURIComponent(buildId)}`,
      JSON.stringify({ request_id: requestId, scenario }),
      false,
    );
    return parseAuthorDeveloperTestResultText(await response.text());
  }

  async prepare(request: PrepareRequestWire): Promise<PrepareResultWire> {
    const response = await this.request(
      "POST",
      "/v1/prepare",
      JSON.stringify(request),
    );
    const result = parsePrepareResultText(await response.text());
    if (result.request_id !== request.request_id) {
      throw new DryvApiError(
        `prepare response request ID mismatch: expected ${request.request_id}, received ${result.request_id}`,
      );
    }
    return result;
  }

  async validate(
    request: EngineRequest,
    build: AuthoringBuildReference | null = null,
    sourceBuilds: readonly AuthoredSourceBuildRef[] = [],
  ): Promise<ValidationResult> {
    const synced = await this.syncWorkspace(request);
    const response = await this.request(
      "POST",
      buildOperationPath(build, "validate", sourceBuilds),
      encodeEngineRequest(request, "validate", synced ? "digest" : "inline"),
    );
    const result = parseValidationResultText(await response.text());
    if (result.requestId !== request.requestId) {
      throw new DryvApiError(
        `validation response request ID mismatch: expected ${request.requestId}, received ${result.requestId}`,
      );
    }
    return result;
  }

  async plan(
    request: EngineRequest,
    build: AuthoringBuildReference | null = null,
    sourceBuilds: readonly AuthoredSourceBuildRef[] = [],
  ): Promise<PlanResult> {
    const synced = await this.syncWorkspace(request);
    const response = await this.request(
      "POST",
      buildOperationPath(build, "plan", sourceBuilds),
      encodeEngineRequest(request, "plan", synced ? "digest" : "inline"),
      false,
    );
    const result = parsePlanResultText(await response.text());
    if (result.requestId !== request.requestId) {
      throw new DryvApiError(
        `plan response request ID mismatch: expected ${request.requestId}, received ${result.requestId}`,
      );
    }
    return result;
  }

  async ingestAuthoring(
    sessionId: string,
    buildId: string,
    frames: AsyncIterable<string>,
  ): Promise<AuthoringCompletionWire> {
    const url = new URL(this.baseUrl);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    const base = url.pathname.replace(/\/$/, "");
    url.pathname = `${base}/v1/authoring/${encodeURIComponent(sessionId)}/${encodeURIComponent(buildId)}`;
    this.applyActivityQuery(url);

    return await new Promise<AuthoringCompletionWire>((resolve, reject) => {
      const socket = new WebSocket(url.toString());
      let settled = false;
      let terminal = false;

      const fail = (error: DryvApiError): void => {
        if (settled) return;
        settled = true;
        clearTimeout(timeout);
        closeSocket(socket);
        reject(error);
      };

      const timeout = setTimeout(() => {
        fail(
          new DryvApiError(
            `Dryv authoring stream timed out after ${this.timeoutMs} ms`,
          ),
        );
      }, this.timeoutMs);

      socket.addEventListener(
        "open",
        () => {
          void (async () => {
            try {
              for await (const frame of frames) {
                if (settled) return;
                await waitForSocketCapacity(socket);
                socket.send(frame);
              }
            } catch (error: unknown) {
              fail(
                new DryvApiError(
                  `Could not stream authoring compiler output: ${errorMessage(error)}`,
                  { cause: error },
                ),
              );
            }
          })();
        },
        { once: true },
      );

      socket.addEventListener("message", (message) => {
        if (typeof message.data !== "string") {
          fail(
            new DryvApiError(
              "Dryv API returned an unexpected binary authoring message",
            ),
          );
          return;
        }
        try {
          const data = JSON.parse(message.data) as Record<string, unknown>;
          if (data.type === "authoring.failed") {
            terminal = true;
            fail(
              new DryvApiError(
                typeof data.message === "string"
                  ? data.message
                  : "authoring ingestion failed",
              ),
            );
            return;
          }
          if (data.type !== "authoring.completed") {
            throw new TypeError(
              `unsupported authoring API message ${String(data.type)}`,
            );
          }
          if (data.sessionId !== sessionId || data.buildId !== buildId) {
            throw new TypeError("authoring completion correlation mismatch");
          }
          if (
            typeof data.itemCount !== "number" ||
            !Number.isInteger(data.itemCount) ||
            data.itemCount < 0
          ) {
            throw new TypeError("authoring completion itemCount is invalid");
          }
          if (
            typeof data.digest !== "string" ||
            !data.digest.startsWith("sha256:")
          ) {
            throw new TypeError("authoring completion digest is invalid");
          }
          terminal = true;
          settled = true;
          clearTimeout(timeout);
          resolve({
            type: "authoring.completed",
            sessionId,
            buildId,
            itemCount: data.itemCount,
            digest: data.digest,
          });
          closeSocket(socket);
        } catch (error: unknown) {
          fail(
            new DryvApiError(
              `Invalid authoring response: ${errorMessage(error)}`,
              { cause: error },
            ),
          );
        }
      });

      socket.addEventListener(
        "error",
        (event) => {
          const detail =
            event instanceof ErrorEvent && event.message
              ? `: ${event.message}`
              : "";
          fail(
            new DryvApiError(
              `Could not connect to Dryv authoring API${detail}`,
            ),
          );
        },
        { once: true },
      );
      socket.addEventListener(
        "close",
        () => {
          if (!terminal && !settled) {
            fail(
              new DryvApiError(
                "Dryv authoring stream closed before completion",
              ),
            );
          }
        },
        { once: true },
      );
    });
  }

  async discardAuthoring(sessionId: string, buildId: string): Promise<void> {
    const path = `/v1/authoring/${encodeURIComponent(sessionId)}/${encodeURIComponent(buildId)}`;
    await this.request("DELETE", path);
  }

  async generate(
    request: EngineRequest,
    onEvent: (event: ApiGenerationEvent) => void,
    build: AuthoringBuildReference | null = null,
    previousEvidence: GenerationEvidence | null = null,
    sourceBuilds: readonly AuthoredSourceBuildRef[] = [],
  ): Promise<GenerationCompleted> {
    const synced = await this.syncWorkspace(request);
    const url = new URL(this.baseUrl);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    const operationPath = buildOperationPath(build, "generate");
    const [pathname, query] = operationPath.split("?");
    url.pathname = `${url.pathname.replace(/\/$/, "")}${pathname}`;
    url.search = query ?? "";
    for (const entry of sourceBuilds) {
      url.searchParams.append("source", `${entry.source}:${entry.buildId}`);
    }
    this.applyActivityQuery(url);

    return await new Promise<GenerationCompleted>((resolve, reject) => {
      const socket = new WebSocket(url.toString());
      let terminal = false;
      let settled = false;

      const fail = (error: DryvApiError): void => {
        if (settled) return;
        settled = true;
        closeSocket(socket);
        reject(error);
      };

      const settle = (event: GenerationCompleted): void => {
        if (settled) return;
        settled = true;
        resolve(event);
        closeSocket(socket);
      };

      const parts: string[] = [];
      socket.addEventListener(
        "open",
        () => {
          socket.send(
            encodeGenerationStart(
              request,
              synced ? "digest" : "inline",
              previousEvidence,
            ),
          );
        },
        { once: true },
      );
      socket.addEventListener("message", (message) => {
        if (typeof message.data !== "string") {
          fail(
            new DryvApiError(
              "Dryv API returned an unexpected binary generation message",
            ),
          );
          return;
        }
        try {
          const raw = joinMessageParts(parts, message.data);
          if (raw === undefined) return;
          const event = parseGenerationEventText(raw);
          if (event.requestId !== request.requestId) {
            throw new TypeError(
              `generation event request ID mismatch: expected ${request.requestId}, received ${event.requestId}`,
            );
          }
          onEvent(event);
          if (event instanceof GenerationFailed) {
            terminal = true;
            fail(
              new DryvApiError(event.message, { requestId: event.requestId }),
            );
            return;
          }
          if (event instanceof GenerationCompleted) {
            terminal = true;
            settle(event);
          }
        } catch (error: unknown) {
          fail(
            new DryvApiError(
              `Invalid generation response: ${errorMessage(error)}`,
              { cause: error },
            ),
          );
        }
      });
      socket.addEventListener(
        "error",
        (event) => {
          const detail =
            event instanceof ErrorEvent && event.message
              ? `: ${event.message}`
              : "";
          fail(new DryvApiError(`Could not connect to Dryv API${detail}`));
        },
        { once: true },
      );
      socket.addEventListener(
        "close",
        (event) => {
          if (!terminal && !settled) {
            const reason = event.reason ? `: ${event.reason}` : "";
            const hint =
              event.code === 1009
                ? ". The Engine refused a message as too large (a big project sends its previous generation evidence back); start the Engine with a higher --max-request-size-mb or DRYV_API_MAX_REQUEST_SIZE_MB"
                : "";
            fail(
              new DryvApiError(
                `Dryv API generation stream closed before completion (code ${event.code}${reason})${hint}`,
              ),
            );
          }
        },
        { once: true },
      );
    });
  }

  private applyActivityQuery(url: URL): void {
    if (this.activityContext === null) return;
    url.searchParams.set("clientSession", this.activityContext.clientSessionId);
    url.searchParams.set(
      "projectSession",
      this.activityContext.projectSessionId,
    );
  }

  private activityHeaders(): Headers {
    const headers = new Headers();
    if (this.activityContext !== null) {
      headers.set("Dryv-Client-Session", this.activityContext.clientSessionId);
      headers.set(
        "Dryv-Project-Session",
        this.activityContext.projectSessionId,
      );
    }
    return headers;
  }

  /** " [server: ...]": which server answered and whether it looks like a Dryv Engine. */
  private async answeredBy(): Promise<string> {
    const probe = await probeEngine(this.baseUrl.toString());
    return ` [server: ${describeProbe(this.baseUrl.toString(), probe)}]`;
  }

  private async request(
    method: "GET" | "POST" | "DELETE",
    pathname: string,
    body: string | null = null,
    timeout = true,
  ): Promise<Response> {
    const url = new URL(pathname, this.baseUrl);
    let response: Response;
    try {
      const headers = this.activityHeaders();
      const init: RequestInit = {
        method,
        headers,
      };
      if (timeout) {
        init.signal = AbortSignal.timeout(this.timeoutMs);
      }
      if (body !== null) {
        headers.set("content-type", "application/json");
        init.body = body;
      }
      response = await fetch(url, init);
    } catch (error: unknown) {
      throw new DryvApiError(
        `Could not connect to Dryv API at ${url.origin}: ${errorMessage(error)}`,
        { cause: error },
      );
    }

    if (!response.ok) {
      const raw = await response.text();
      try {
        const apiError = parseApiErrorText(raw);
        throw new DryvApiError(
          `${apiError.message}${await this.answeredBy()}`,
          {
            code: apiError.code,
            requestId: apiError.requestId,
          },
        );
      } catch (error: unknown) {
        if (!(error instanceof DryvApiError))
          throw new DryvApiError(
            `Dryv API returned HTTP ${response.status}: ${raw || response.statusText}${await this.answeredBy()}`,
          );
        throw error;
      }
    }
    return response;
  }

  private async syncWorkspace(request: EngineRequest): Promise<boolean> {
    if (this.activityContext === null || request.files.length === 0)
      return false;
    const digests = [
      ...new Set(request.files.map((file) => contentDigest(file.content))),
    ].sort();
    const inventory = await this.request(
      "POST",
      "/v1/workspace/inventory",
      JSON.stringify({ digests }),
      false,
    );
    const inventoryPayload = (await inventory.json()) as { missing?: unknown };
    if (!Array.isArray(inventoryPayload.missing)) return false;
    const missing = new Set(
      inventoryPayload.missing.filter(
        (item): item is string => typeof item === "string",
      ),
    );
    if (missing.size > 0) {
      const uploaded = new Map<string, string>();
      for (const file of request.files) {
        const digest = contentDigest(file.content);
        if (missing.has(digest) && !uploaded.has(digest))
          uploaded.set(digest, file.content);
      }
      await this.request(
        "POST",
        "/v1/workspace/blobs",
        JSON.stringify({
          blobs: [...uploaded].map(([digest, content]) => ({
            digest,
            content,
          })),
        }),
        false,
      );
    }
    return true;
  }
}
