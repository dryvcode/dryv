// Request handling shared by every generated client function.
import type { z } from "zod";

/** Where the API is, and what to send with every request. */
export interface ClientOptions {
  /** For example `http://127.0.0.1:8001`, or `""` for the page's own origin. */
  baseUrl: string;
  /** Extra headers, such as `Authorization`. A function is called before each request. */
  headers?:
    | Record<string, string>
    | (() => Record<string, string> | Promise<Record<string, string>>);
  /** Replaces the global `fetch`. */
  fetch?: (url: string, init: RequestInit) => Promise<Response>;
}

/** A failure the contract declares for an operation. */
export interface Failure<Name extends string, Status extends number> {
  kind: "failure";
  failure: Name;
  status: Status;
  body: unknown;
}

/** Any other error status, such as 401 or 422. */
export interface HttpError {
  kind: "http";
  status: number;
  body: unknown;
}

export type ApiResult<Data, Declared> =
  | { ok: true; status: number; data: Data }
  | { ok: false; error: Declared | HttpError };

/** The server answered successfully with a body that does not match the contract. */
export class ResponseShapeError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown,
    cause: unknown,
  ) {
    super(`The response with status ${status} does not match the contract`, {
      cause,
    });
    this.name = "ResponseShapeError";
  }
}

export interface RequestSpec<Data, Declared> {
  method: string;
  /** Route with `{name}` placeholders. */
  path: string;
  params?: Record<string, unknown>;
  query?: Record<string, unknown>;
  headers?: Record<string, unknown>;
  body?: unknown;
  /** Absent when the operation returns nothing. */
  output?: z.ZodType<Data>;
  /** `code` is what the server sends as `detail.code`. */
  failures: readonly (Declared & { code: string })[];
}

function text(value: unknown): string {
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function url(
  baseUrl: string,
  path: string,
  params: Record<string, unknown>,
  query: Record<string, unknown>,
): string {
  const route = path.replace(/\{([^}]+)\}/g, (_, name: string) => {
    const value = params[name];
    if (value === undefined || value === null || value === "")
      throw new TypeError(`Missing path parameter "${name}"`);
    return encodeURIComponent(text(value));
  });
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(query)) {
    // Absent values are left out; a list repeats its parameter.
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null) search.append(name, text(item));
    }
  }
  const suffix = search.size > 0 ? `?${search.toString()}` : "";
  return `${baseUrl.replace(/\/+$/, "")}${route}${suffix}`;
}

/**
 * The declared failure the response is: same status, and the body's `detail.code` is its code.
 * Anything else is a plain HTTP error, so a validation 422 is never mistaken for a failure that
 * happens to use 422.
 */
function declared<Declared extends { status: number }>(
  failures: readonly (Declared & { code: string })[],
  status: number,
  body: unknown,
): Declared | undefined {
  const code = (body as { detail?: { code?: unknown } } | undefined)?.detail
    ?.code;
  const found = failures.find(
    (item) => item.status === status && item.code === code,
  );
  if (!found) return undefined;
  const { code: _, ...failure } = found;
  return failure as unknown as Declared;
}

export async function send<
  Data,
  Declared extends {
    kind: "failure";
    failure: string;
    status: number;
    body: unknown;
  },
>(
  client: ClientOptions,
  spec: RequestSpec<Data, Omit<Declared, "body">>,
): Promise<ApiResult<Data, Declared>> {
  const extra =
    typeof client.headers === "function"
      ? await client.headers()
      : client.headers;
  const headers = new Headers(extra);
  for (const [name, value] of Object.entries(spec.headers ?? {})) {
    if (value !== undefined && value !== null) headers.set(name, text(value));
  }
  const init: RequestInit = { method: spec.method, headers };
  if (spec.body !== undefined) {
    headers.set("content-type", "application/json");
    init.body = JSON.stringify(spec.body);
  }
  const request =
    client.fetch ??
    ((input: string, options: RequestInit) => fetch(input, options));
  const response = await request(
    url(client.baseUrl, spec.path, spec.params ?? {}, spec.query ?? {}),
    init,
  );
  const raw = await response.text();
  let body: unknown = raw === "" ? undefined : raw;
  try {
    if (raw !== "") body = JSON.parse(raw);
  } catch {
    // Not JSON: keep the text.
  }
  if (!response.ok) {
    const found = declared(spec.failures, response.status, body);
    if (found) return { ok: false, error: { ...found, body } as Declared };
    return {
      ok: false,
      error: { kind: "http", status: response.status, body },
    };
  }
  if (!spec.output)
    return { ok: true, status: response.status, data: undefined as Data };
  const parsed = spec.output.safeParse(body);
  if (!parsed.success)
    throw new ResponseShapeError(response.status, body, parsed.error);
  return { ok: true, status: response.status, data: parsed.data };
}
