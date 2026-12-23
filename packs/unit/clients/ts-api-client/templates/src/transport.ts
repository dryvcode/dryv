/** How the client reaches the API. Call `configureApi` once at startup. */
export interface ApiConfig {
  baseUrl: string;
  credentials?: RequestCredentials;
  redirect?: RequestRedirect;
  headers?: Record<string, string>;
  fetch?: (input: string | URL | Request, init?: RequestInit) => Promise<Response>;
}

/** Every call resolves to a result; it never throws for HTTP errors. */
export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  | { ok: false; status: number; message: string; error?: unknown };

export interface RequestOptions {
  credentials?: RequestCredentials;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

let config: ApiConfig = { baseUrl: "" };

export function configureApi(next: ApiConfig): void {
  config = { ...next };
}

function queryString(query: Record<string, unknown> | undefined): string {
  if (query === undefined) return "";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null) continue;
    for (const item of Array.isArray(value) ? value : [value]) params.append(key, String(item));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

function errorMessage(response: Response, payload: unknown): string {
  if (typeof payload === "object" && payload !== null) {
    if ("message" in payload) return String(payload.message);
    if ("detail" in payload)
      return typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail);
  }
  return response.statusText || `HTTP ${response.status}`;
}

/** Sends one request; used by the generated operation calls. */
export async function request<T>(
  method: string,
  path: string,
  input: { query?: Record<string, unknown>; body?: unknown },
  options: RequestOptions = {},
  outcome?: (response: Response, text: string) => T,
): Promise<ApiResult<T>> {
  const send = config.fetch ?? fetch;
  try {
    const binary = (typeof Blob !== "undefined" && input.body instanceof Blob)
      || (typeof FormData !== "undefined" && input.body instanceof FormData);
    const headers: Record<string, string> = {
      accept: "application/json",
      ...(input.body === undefined || binary ? {} : { "content-type": "application/json" }),
      ...config.headers,
      ...options.headers,
    };
    // Fetch must write the multipart boundary or Blob's own media type.
    if (binary) {
      for (const key of Object.keys(headers)) {
        if (key.toLowerCase() === "content-type") delete headers[key];
      }
    }
    const response = await send(`${config.baseUrl}${path}${queryString(input.query)}`, {
      method,
      redirect: outcome ? "manual" : config.redirect,
      credentials: options.credentials ?? config.credentials,
      headers,
      body: binary ? input.body as Blob | FormData
        : input.body === undefined ? undefined : JSON.stringify(input.body),
      signal: options.signal,
    });
    const text = await response.text();
    if (outcome && response.status >= 200 && response.status < 400) {
      try {
        return { ok: true, status: response.status, data: outcome(response, text) };
      } catch {
        return { ok: false, status: response.status, message: "Invalid HTTP outcome" };
      }
    }
    const payload: unknown = text ? JSON.parse(text) : null;
    if (response.ok) return { ok: true, status: response.status, data: payload as T };
    return { ok: false, status: response.status, message: errorMessage(response, payload), error: payload };
  } catch (error) {
    return { ok: false, status: 0, message: error instanceof Error ? error.message : String(error), error };
  }
}

/** Opens a binary response without buffering its body. */
export async function requestBinary(
  path: string,
  options: RequestOptions = {},
): Promise<ApiResult<Response>> {
  const send = config.fetch ?? fetch;
  try {
    const response = await send(`${config.baseUrl}${path}`, {
      method: "GET",
      redirect: config.redirect,
      credentials: options.credentials ?? config.credentials ?? "include",
      headers: {
        accept: "application/octet-stream",
        ...config.headers,
        ...options.headers,
      },
      signal: options.signal,
    });
    if (response.ok)
      return { ok: true, status: response.status, data: response };
    const payload: unknown = await response.json().catch(() => null);
    return { ok: false, status: response.status, message: errorMessage(response, payload), error: payload };
  } catch (error) {
    return {
      ok: false,
      status: 0,
      message: error instanceof Error ? error.message : String(error),
      error,
    };
  }
}

/** Downloads a binary response into a Blob using the configured API. */
export async function requestBlob(
  path: string,
  options: RequestOptions = {},
): Promise<ApiResult<Blob>> {
  const result = await requestBinary(path, {
    ...options,
    headers: { accept: "application/zip", ...config.headers, ...options.headers },
  });
  if (!result.ok) return result;
  try {
    return { ok: true, status: result.status, data: await result.data.blob() };
  } catch (error) {
    return { ok: false, status: 0, message: error instanceof Error ? error.message : String(error), error };
  }
}
