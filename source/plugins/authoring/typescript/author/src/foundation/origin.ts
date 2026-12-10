import type { AuthorSourceLocation } from "#/contracts/index";

// The directory holding this SDK, whether it runs from `src` or from the built `dist`.
const SDK_ROOT = new URL("../", import.meta.url).pathname;

// `at name (/path/file.ts:12:34)` or `at /path/file.ts:12:34`, with an optional file:// prefix.
const FRAME =
  /^\s*at (?:.*\()?(?:file:\/\/)?(\/.+?|[A-Za-z]:\\.+?):(\d+):(\d+)\)?$/;

/** Source location of the user code that is creating a declaration, when the stack reveals it. */
export function callerOrigin(): AuthorSourceLocation | undefined {
  for (const frame of new Error().stack?.split("\n") ?? []) {
    const match = FRAME.exec(frame);
    const [, path, line, column] = match ?? [];
    if (path === undefined || path.startsWith(SDK_ROOT)) continue;
    return { path, line: Number(line), column: Number(column) };
  }
  return undefined;
}
