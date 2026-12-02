import { access } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

import {
  type AuthorState,
  DRYV_APP_BRAND,
  DRYV_PROJECT_BRAND,
} from "@dryvcode/author";
import { CompilerError, ErrorCode } from "#/errors";
import { validateAuthorState } from "#/validation/state";

async function exists(file: string): Promise<boolean> {
  try {
    await access(file);
    return true;
  } catch {
    return false;
  }
}

export async function loadAuthorState(
  entrypoint: string,
): Promise<AuthorState> {
  const resolved = path.resolve(entrypoint);
  if (!(await exists(resolved))) {
    throw new CompilerError(
      ErrorCode.ENTRYPOINT_MISSING,
      `TypeScript authoring entrypoint does not exist: ${resolved}`,
    );
  }
  let moduleValue: Record<string, unknown>;
  try {
    moduleValue = (await import(pathToFileURL(resolved).href)) as Record<
      string,
      unknown
    >;
  } catch (error: unknown) {
    throw new CompilerError(
      ErrorCode.EXECUTION_FAILED,
      `failed to load TypeScript authoring entrypoint ${resolved}: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
  const exported = moduleValue.default;
  if (typeof exported !== "object" || exported === null) {
    throw new CompilerError(
      ErrorCode.EXPORT_INVALID,
      "TypeScript authoring entrypoint must default-export dryv.app(...) or dryv.project(...)",
    );
  }
  const candidate = exported as Record<PropertyKey, unknown>;
  if (
    (candidate[DRYV_APP_BRAND] !== true &&
      candidate[DRYV_PROJECT_BRAND] !== true) ||
    typeof candidate.snapshot !== "function"
  ) {
    throw new CompilerError(
      ErrorCode.EXPORT_INVALID,
      "TypeScript authoring default export is not a Dryv authored app or project",
    );
  }
  let state: unknown;
  try {
    state = Reflect.apply(
      candidate.snapshot as (...args: readonly unknown[]) => unknown,
      exported,
      [],
    );
  } catch (error: unknown) {
    throw new CompilerError(
      ErrorCode.EXECUTION_FAILED,
      `failed to snapshot TypeScript authoring app: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
  validateAuthorState(state);
  return state;
}
