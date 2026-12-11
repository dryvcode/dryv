import { access, readFile, realpath } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

export interface EnvironmentReport {
  readonly status:
    | "READY"
    | "ENTRYPOINT_MISSING"
    | "AUTHOR_PACKAGE_MISSING"
    | "AUTHOR_PACKAGE_INVALID";
  readonly runtime: "bun" | "node" | "deno";
  readonly runtimeExecutable: string;
  readonly runtimeVersion: string;
  readonly projectRoot: string;
  readonly entrypoint: string;
  readonly authorVersion?: string;
  readonly authorRepresentation?: string;
  readonly message?: string;
}

async function exists(file: string): Promise<boolean> {
  try {
    await access(file);
    return true;
  } catch {
    return false;
  }
}

async function findProjectRoot(entrypoint: string): Promise<string> {
  let current = path.dirname(path.resolve(entrypoint));
  while (true) {
    if (await exists(path.join(current, "package.json"))) return current;
    const parent = path.dirname(current);
    if (parent === current) return path.dirname(path.resolve(entrypoint));
    current = parent;
  }
}

function packageImportPath(manifest: Record<string, unknown>): string {
  const exportsValue = manifest.exports;
  if (
    typeof exportsValue === "object" &&
    exportsValue !== null &&
    !Array.isArray(exportsValue)
  ) {
    const root = (exportsValue as Record<string, unknown>)["."];
    if (typeof root === "object" && root !== null && !Array.isArray(root)) {
      const importValue = (root as Record<string, unknown>).import;
      if (typeof importValue === "string" && importValue.trim()) {
        return importValue;
      }
    }
    if (typeof root === "string" && root.trim()) return root;
  }
  return "./dist/index.js";
}

export async function inspectEnvironment(
  entrypoint: string,
): Promise<EnvironmentReport> {
  const resolved = path.resolve(entrypoint);
  const sourcePath = (await exists(resolved))
    ? await realpath(resolved)
    : resolved;
  const projectRoot = await findProjectRoot(sourcePath);
  const base = {
    runtime:
      process.versions.deno !== undefined
        ? ("deno" as const)
        : process.versions.bun === undefined
          ? ("node" as const)
          : ("bun" as const),
    runtimeExecutable: process.execPath,
    runtimeVersion:
      process.versions.deno ?? process.versions.bun ?? process.versions.node,
    projectRoot,
    entrypoint: resolved,
  };
  if (!(await exists(resolved))) {
    return {
      ...base,
      status: "ENTRYPOINT_MISSING",
      message: `TypeScript authoring entrypoint does not exist: ${resolved}`,
    };
  }
  // Resolve from the entrypoint through its ancestors, as runtime package imports do.
  // A workspace may hoist Author above the nearest package.json.
  let directory = path.dirname(sourcePath);
  let authorManifest: string | undefined;
  for (;;) {
    const candidate = path.join(
      directory,
      "node_modules",
      "@dryvcode",
      "author",
      "package.json",
    );
    if (await exists(candidate)) {
      authorManifest = candidate;
      break;
    }
    const parent = path.dirname(directory);
    if (parent === directory) break;
    directory = parent;
  }
  if (authorManifest === undefined) {
    return {
      ...base,
      status: "AUTHOR_PACKAGE_MISSING",
      message: `@dryvcode/author is not installed for project ${projectRoot}`,
    };
  }
  try {
    const manifestValue = JSON.parse(
      await readFile(authorManifest, "utf8"),
    ) as unknown;
    if (
      typeof manifestValue !== "object" ||
      manifestValue === null ||
      Array.isArray(manifestValue)
    ) {
      throw new TypeError("package manifest must be an object");
    }
    const manifest = manifestValue as Record<string, unknown>;
    const authorVersion =
      typeof manifest.version === "string" ? manifest.version : undefined;
    const modulePath = path.resolve(
      path.dirname(authorManifest),
      packageImportPath(manifest),
    );
    const moduleValue = (await import(
      pathToFileURL(modulePath).href
    )) as Record<string, unknown>;
    const authorRepresentation =
      typeof moduleValue.AUTHOR_REPRESENTATION_VERSION === "string"
        ? moduleValue.AUTHOR_REPRESENTATION_VERSION
        : undefined;
    if (authorVersion === undefined || authorRepresentation === undefined) {
      return {
        ...base,
        status: "AUTHOR_PACKAGE_INVALID",
        ...(authorVersion === undefined ? {} : { authorVersion }),
        message:
          "@dryvcode/author does not expose required version/representation metadata",
      };
    }
    return { ...base, status: "READY", authorVersion, authorRepresentation };
  } catch (error: unknown) {
    return {
      ...base,
      status: "AUTHOR_PACKAGE_INVALID",
      message: `failed to inspect @dryvcode/author: ${error instanceof Error ? error.message : String(error)}`,
    };
  }
}
