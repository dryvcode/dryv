/** Only the checkout runner assigns this port. Never turn it into a remote host. */
export function localApiUrl(env: NodeJS.ProcessEnv): string {
  const port = env.DRYV_EXAMPLE_ENGINE_PORT ?? "8750";
  if (!/^[1-9][0-9]{0,4}$/.test(port) || Number(port) > 65535)
    throw new Error("DRYV_EXAMPLE_ENGINE_PORT must be a port from 1 to 65535");
  return `http://127.0.0.1:${port}`;
}

/** The Engine used when neither --api, DRYV_API_URL nor `servers.api` in dryv.yaml names one: a local Engine. */
export const LOCAL_API_URL = localApiUrl(process.env);
export const DEFAULT_API_URL = process.env.DRYV_API_URL ?? LOCAL_API_URL;

/** The Engine URL commands fall back to when `--api` is not given. */
export function getDefaultApiUrl(): string {
  return DEFAULT_API_URL;
}
