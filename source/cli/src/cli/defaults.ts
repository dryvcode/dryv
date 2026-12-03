/** The Engine used when neither --api, DRYV_API_URL nor `servers.api` in dryv.yaml names one: a local Engine. */
export const LOCAL_API_URL = "http://127.0.0.1:8750";
export const DEFAULT_API_URL = process.env.DRYV_API_URL ?? LOCAL_API_URL;

/** The Engine URL commands fall back to when `--api` is not given. */
export function getDefaultApiUrl(): string {
  return DEFAULT_API_URL;
}
