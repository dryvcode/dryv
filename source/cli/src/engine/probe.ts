import net from "node:net";

/** What answered at an Engine URL, so failures can say which server replied and whether it is a Dryv Engine. */
export type EngineProbe =
  | { readonly state: "engine"; readonly version: string | null }
  | {
      readonly state: "other";
      readonly status: number;
      readonly detail: string;
    }
  /** Nothing is listening (connection refused or unreachable). */
  | { readonly state: "down"; readonly detail: string }
  /** The port accepts connections but nothing answered in time: an Engine that is busy, or a stuck server. */
  | { readonly state: "busy"; readonly detail: string };

const PROBE_TIMEOUT_MS = 2000;

/** True when a TCP connection to the URL's host and port succeeds; the error text otherwise. */
function tcpConnect(baseUrl: string): Promise<true | string> {
  const url = new URL(baseUrl);
  const port = Number(url.port || (url.protocol === "https:" ? 443 : 80));
  return new Promise((resolve) => {
    const socket = net.connect({ host: url.hostname, port });
    const finish = (result: true | string): void => {
      socket.destroy();
      resolve(result);
    };
    socket.setTimeout(PROBE_TIMEOUT_MS, () => finish("connection timed out"));
    socket.once("connect", () => finish(true));
    socket.once("error", (error) => finish(error.message));
  });
}

export async function probeEngine(
  baseUrl: string,
  fetcher: typeof fetch = fetch,
): Promise<EngineProbe> {
  if (fetcher === fetch) {
    const connected = await tcpConnect(baseUrl);
    if (connected !== true) return { state: "down", detail: connected };
  }
  let response: Response;
  try {
    response = await fetcher(new URL("/", baseUrl), {
      signal: AbortSignal.timeout(PROBE_TIMEOUT_MS),
    });
  } catch (error: unknown) {
    const detail = error instanceof Error ? error.message : String(error);
    const timedOut =
      error instanceof Error &&
      (error.name === "TimeoutError" || error.name === "AbortError");
    // The port accepted a connection (fetcher given by a caller is treated the same way).
    return timedOut ? { state: "busy", detail } : { state: "down", detail };
  }
  const text = await response.text().catch(() => "");
  try {
    const parsed: unknown = JSON.parse(text);
    if (
      response.ok &&
      typeof parsed === "object" &&
      parsed !== null &&
      "kind" in parsed &&
      parsed.kind === "DRYV_API"
    ) {
      const version =
        "version" in parsed && typeof parsed.version === "string"
          ? parsed.version
          : null;
      return { state: "engine", version };
    }
  } catch {
    // Not JSON: not an Engine.
  }
  return {
    state: "other",
    status: response.status,
    detail: text.slice(0, 120).replace(/\s+/g, " ").trim(),
  };
}

/** One sentence naming the server at `baseUrl` and whether it looks like a Dryv Engine. */
export function describeProbe(baseUrl: string, probe: EngineProbe): string {
  const origin = new URL(baseUrl).origin;
  switch (probe.state) {
    case "engine":
      return `${origin} answered and looks like a Dryv Engine${probe.version === null ? "" : ` (version ${probe.version})`}`;
    case "other":
      return `${origin} answered HTTP ${probe.status} but does not look like a Dryv Engine${probe.detail === "" ? "" : ` (${probe.detail})`}`;
    case "busy":
      return `${origin} is listening but did not answer within ${PROBE_TIMEOUT_MS / 1000} s (${probe.detail})`;
    case "down":
      return `nothing answered at ${origin} (${probe.detail})`;
  }
}
