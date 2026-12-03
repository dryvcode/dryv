import { createHash } from "node:crypto";
import { realpath } from "node:fs/promises";

/**
 * Derive an operational project-session identity for clients using the same local workspace.
 * The path itself is never sent to the API; only the opaque digest-derived identifier is used.
 */
export async function projectSessionId(root: string): Promise<string> {
  const canonicalRoot = await realpath(root);
  const digest = createHash("sha256").update(canonicalRoot).digest("hex");
  return `project-${digest.slice(0, 16)}`;
}
