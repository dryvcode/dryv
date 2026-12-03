import { createHash } from "node:crypto";
import { mkdir, realpath, rm, stat } from "node:fs/promises";
import path from "node:path";
import { spawnProcess, streamText, which } from "#root/src/platform/process.js";
import { gitCacheRoot, touchPath } from "#root/src/workspace/storage.js";
import {
  GitPackProvenance,
  type GitPackSource,
  type PackResolveRequest,
  ResolvedPackResource,
} from "./contracts.ts";
import {
  collectResourceDirectory,
  type ResourceLimits,
  resolveDeclaredPath,
} from "./files.ts";

export class NativeGitUnavailableError extends Error {
  constructor() {
    super("native Git is not available in this environment");
    this.name = "NativeGitUnavailableError";
  }
}

export interface GitPackResolverOptions {
  readonly cacheRoot?: string;
  readonly limits?: ResourceLimits;
  readonly requirePackManifest?: boolean;
}

interface GitRunResult {
  readonly stdout: string;
  readonly stderr: string;
}

function repositoryCacheKey(repository: string): string {
  return createHash("sha256")
    .update(repository, "utf8")
    .digest("hex")
    .slice(0, 32);
}

async function exists(candidate: string): Promise<boolean> {
  try {
    await stat(candidate);
    return true;
  } catch {
    return false;
  }
}

function processEnv(): Record<string, string | undefined> {
  return { ...process.env };
}

async function runGit(
  args: readonly string[],
  cwd?: string,
): Promise<GitRunResult> {
  const git = which("git", cwd === undefined ? {} : { cwd });
  if (git === null) throw new NativeGitUnavailableError();

  const subprocess = spawnProcess([git, ...args], {
    ...(cwd === undefined ? {} : { cwd }),
    env: processEnv(),
    stdin: "inherit",
    stdout: "pipe",
    stderr: "pipe",
  });

  const [exitCode, stdout, stderr] = await Promise.all([
    subprocess.exited,
    streamText(subprocess.stdout),
    streamText(subprocess.stderr),
  ]).catch((error: unknown) => {
    if (error instanceof Error && "code" in error && error.code === "ENOENT") {
      throw new NativeGitUnavailableError();
    }
    throw error;
  });
  const result = { stdout, stderr };
  if (exitCode === 0) return result;

  const detail = stderr.trim();
  throw new Error(
    detail ? `Git failed: ${detail}` : `Git failed with exit code ${exitCode}`,
  );
}

async function ensureBareRepository(
  repositoryDirectory: string,
): Promise<void> {
  if (await exists(repositoryDirectory)) return;
  await mkdir(path.dirname(repositoryDirectory), { recursive: true });
  await runGit(["init", "--bare", "--quiet", repositoryDirectory]);
}

async function materializeCheckout(
  repositoryDirectory: string,
  checkoutDirectory: string,
  resolvedRevision: string,
): Promise<void> {
  if (await exists(checkoutDirectory)) {
    try {
      const current = (
        await runGit(["-C", checkoutDirectory, "rev-parse", "HEAD"])
      ).stdout.trim();
      if (current === resolvedRevision) return;
    } catch {
      // Stale or incomplete checkout: remove it and recreate from the cached Git objects.
    }
    await rm(checkoutDirectory, { recursive: true, force: true });
  }

  await mkdir(path.dirname(checkoutDirectory), { recursive: true });
  await runGit(["--git-dir", repositoryDirectory, "worktree", "prune"]);
  await runGit([
    "--git-dir",
    repositoryDirectory,
    "worktree",
    "add",
    "--quiet",
    "--detach",
    "--force",
    checkoutDirectory,
    resolvedRevision,
  ]);
}

// Worktree changes in one bare repository run one at a time.
const repositoryLocks = new Map<string, Promise<unknown>>();

function serialized<T>(
  repositoryDirectory: string,
  action: () => Promise<T>,
): Promise<T> {
  const previous =
    repositoryLocks.get(repositoryDirectory) ?? Promise.resolve();
  const next = previous.catch(() => undefined).then(action);
  repositoryLocks.set(repositoryDirectory, next);
  return next;
}

// One fetch per repository and revision per process: packs from the same repo share it.
const fetches = new Map<string, Promise<string>>();

function fetchRevision(
  repositoryDirectory: string,
  repository: string,
  requestedRevision: string,
): Promise<string> {
  const key = `${repositoryDirectory}\0${repository}\0${requestedRevision}`;
  let pending = fetches.get(key);
  if (pending === undefined) {
    pending = fetchRevisionOnce(
      repositoryDirectory,
      repository,
      requestedRevision,
    );
    fetches.set(key, pending);
    pending.catch(() => fetches.delete(key));
  }
  return pending;
}

async function fetchRevisionOnce(
  repositoryDirectory: string,
  repository: string,
  requestedRevision: string,
): Promise<string> {
  // A full commit id already in the cache never changes: no network needed.
  if (/^[0-9a-f]{40}([0-9a-f]{24})?$/i.test(requestedRevision)) {
    try {
      await runGit([
        "--git-dir",
        repositoryDirectory,
        "cat-file",
        "-e",
        `${requestedRevision}^{commit}`,
      ]);
      return requestedRevision.toLowerCase();
    } catch {
      // Not cached yet: fetch it.
    }
  }
  await runGit([
    "--git-dir",
    repositoryDirectory,
    "fetch",
    "--quiet",
    "--force",
    "--depth=1",
    "--no-tags",
    "--",
    repository,
    requestedRevision,
  ]);
  const resolved = (
    await runGit(["--git-dir", repositoryDirectory, "rev-parse", "FETCH_HEAD"])
  ).stdout.trim();
  if (!/^[0-9a-f]{40,64}$/i.test(resolved)) {
    throw new Error("Git returned an invalid resolved revision");
  }
  return resolved;
}

export async function resolveGitPack(
  projectRootInput: string,
  request: PackResolveRequest & { readonly source: GitPackSource },
  options: GitPackResolverOptions = {},
): Promise<ResolvedPackResource> {
  const projectRoot = await realpath(projectRootInput);
  await runGit(["--version"], projectRoot);

  const cacheRoot =
    options.cacheRoot === undefined
      ? gitCacheRoot()
      : path.resolve(options.cacheRoot);
  const key = repositoryCacheKey(request.source.repository);
  const repositoryDirectory = path.join(
    cacheRoot,
    "repositories",
    `${key}.git`,
  );
  await ensureBareRepository(repositoryDirectory);

  const requestedRevision = request.source.revision ?? "HEAD";
  const resolvedRevision = await fetchRevision(
    repositoryDirectory,
    request.source.repository,
    requestedRevision,
  );

  const checkoutDirectory = path.join(
    cacheRoot,
    "checkouts",
    key,
    resolvedRevision,
  );
  await serialized(repositoryDirectory, () =>
    materializeCheckout(
      repositoryDirectory,
      checkoutDirectory,
      resolvedRevision,
    ),
  );
  await touchPath(repositoryDirectory);
  await touchPath(path.dirname(checkoutDirectory));
  const packRoot =
    request.source.path === undefined
      ? checkoutDirectory
      : resolveDeclaredPath(
          checkoutDirectory,
          request.source.path,
          "git pack path",
        );
  const collected = await collectResourceDirectory(packRoot, options.limits, {
    requirePackManifest: options.requirePackManifest ?? true,
  });
  const provenance = new GitPackProvenance(
    request.source.repository,
    request.source.revision ?? null,
    resolvedRevision,
    request.source.path ?? null,
    collected.contentDigest,
  );

  return new ResolvedPackResource(
    request.requestId,
    request.pack,
    collected.files,
    collected.contentDigest,
    provenance,
  );
}
