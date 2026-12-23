import { createHash, randomUUID } from "node:crypto";
import {
  link,
  lstat,
  mkdir,
  readFile,
  rename,
  rmdir,
  unlink,
  writeFile,
} from "node:fs/promises";
import path from "node:path";
import chalk from "chalk";
import { createTwoFilesPatch } from "diff";

import {
  type ApiGenerationEvent,
  ArtifactChunk,
  ArtifactCompleted,
  ArtifactStarted,
  GenerationDiagnostic,
  type ArtifactStreamKind,
} from "#root/src/contracts/api.js";
import {
  type ArtifactAction,
  GeneratedArtifact,
  type TraceReference,
} from "#root/src/contracts/foundation.js";

interface ActiveArtifact {
  readonly id: string;
  readonly action: ArtifactAction;
  readonly kind: ArtifactStreamKind;
  readonly trace: readonly TraceReference[];
  readonly ownership: "managed" | "scaffold";
  readonly pack: string;
  readonly artifact: string;
  readonly role: string;
  readonly textChunks: string[];
  readonly binaryChunks: Uint8Array[];
}

function decodeBase64(value: string): Uint8Array {
  const decoded = Buffer.from(value, "base64");
  const normalizedInput = value.replace(/=+$/, "");
  const normalizedOutput = decoded.toString("base64").replace(/=+$/, "");
  if (normalizedInput !== normalizedOutput) {
    throw new TypeError("artifact chunk contains invalid base64 content");
  }
  return decoded;
}

function concatenate(chunks: readonly Uint8Array[]): Uint8Array {
  if (chunks.length === 0) return new Uint8Array();
  return Buffer.concat(chunks.map((chunk) => Buffer.from(chunk)));
}

/** Live feedback while artifacts stream in: called after each completed artifact, and once at the end. */
export interface ArtifactProgress {
  received(count: number, artifact?: GeneratedArtifact): void;
  interrupt?(): void;
  finished(count: number): void;
}

export class GenerationCollector {
  readonly #progress: ArtifactProgress | undefined;
  constructor(progress?: ArtifactProgress) {
    this.#progress = progress;
  }
  readonly #active = new Map<string, ActiveArtifact>();
  readonly #completedPaths = new Set<string>();
  readonly #artifacts: GeneratedArtifact[] = [];

  accept(event: ApiGenerationEvent): void {
    if (event instanceof GenerationDiagnostic) this.#progress?.interrupt?.();
    if (event instanceof ArtifactStarted) {
      if (
        this.#active.has(event.path) ||
        this.#completedPaths.has(event.path)
      ) {
        throw new TypeError(`duplicate generated artifact path: ${event.path}`);
      }
      this.#active.set(event.path, {
        id: event.id,
        action: event.action,
        kind: event.kind,
        trace: event.trace,
        ownership: event.ownership,
        pack: event.pack,
        artifact: event.artifact,
        role: event.role,
        textChunks: [],
        binaryChunks: [],
      });
      return;
    }
    if (event instanceof ArtifactChunk) {
      const active = this.#active.get(event.path);
      if (active === undefined)
        throw new TypeError(
          `artifact chunk received before start: ${event.path}`,
        );
      if (active.action !== "write" || active.kind === "delete") {
        throw new TypeError(
          `delete artifact cannot receive content: ${event.path}`,
        );
      }
      if (active.kind === "text") {
        if (event.encoding !== "text") {
          throw new TypeError(
            `text artifact received ${event.encoding} content: ${event.path}`,
          );
        }
        active.textChunks.push(event.content);
      } else {
        if (event.encoding !== "base64") {
          throw new TypeError(
            `binary artifact received ${event.encoding} content: ${event.path}`,
          );
        }
        active.binaryChunks.push(decodeBase64(event.content));
      }
      return;
    }
    if (event instanceof ArtifactCompleted) {
      const active = this.#active.get(event.path);
      if (active === undefined)
        throw new TypeError(`artifact completed before start: ${event.path}`);
      this.#active.delete(event.path);
      this.#completedPaths.add(event.path);
      const content =
        active.kind === "delete"
          ? null
          : active.kind === "text"
            ? active.textChunks.join("")
            : concatenate(active.binaryChunks);
      this.#artifacts.push(
        new GeneratedArtifact(
          active.id,
          event.path,
          active.action,
          content,
          active.trace,
          active.kind,
          active.ownership,
          active.pack,
          active.artifact,
          active.role,
        ),
      );
      this.#progress?.received(this.#artifacts.length, this.#artifacts.at(-1));
    }
  }

  finish(): readonly GeneratedArtifact[] {
    if (this.#active.size > 0) {
      throw new TypeError(
        `generation ended with incomplete artifacts: ${[...this.#active.keys()].join(", ")}`,
      );
    }
    this.#progress?.finished(this.#artifacts.length);
    return Object.freeze([...this.#artifacts]);
  }
}

/** skip: a scaffold that already exists; the project owns it and Dryv never touches it. */
export type ArtifactChangeKind =
  | "create"
  | "modify"
  | "delete"
  | "unchanged"
  | "skip";
export type CurrentArtifactContent = string | Uint8Array | null;
export type ConflictResolution = "block" | "overwrite" | "keep";

export interface ArtifactApplyOptions {
  readonly baselineDigests?: ReadonlyMap<string, string>;
  readonly conflictResolution?: ConflictResolution;
}

export interface ManagedArtifactConflict {
  readonly path: string;
  readonly artifact: string;
  readonly baselineDigest: string;
  readonly currentDigest: string;
  readonly desiredDigest: string;
}

export class ManagedArtifactConflictError extends Error {
  readonly conflicts: readonly ManagedArtifactConflict[];

  constructor(conflicts: readonly ManagedArtifactConflict[]) {
    super(
      `managed generated files have manual edits and definition changes:\n${conflicts.map((conflict) => conflict.path).join("\n")}`,
    );
    this.name = "ManagedArtifactConflictError";
    this.conflicts = Object.freeze([...conflicts]);
  }
}

export class ArtifactChange {
  readonly kind: ArtifactChangeKind;
  readonly artifact: GeneratedArtifact;
  readonly currentContent: CurrentArtifactContent;

  constructor(
    kind: ArtifactChangeKind,
    artifact: GeneratedArtifact,
    currentContent: CurrentArtifactContent = null,
  ) {
    if (!["create", "modify", "delete", "unchanged", "skip"].includes(kind)) {
      throw new TypeError(`unsupported artifact change kind: ${kind}`);
    }
    this.kind = kind;
    this.artifact = artifact;
    this.currentContent = currentContent;
    Object.freeze(this);
  }
}

export function resolveSafeProjectPath(root: string, relative: string): string {
  if (
    typeof relative !== "string" ||
    relative.trim() === "" ||
    relative.includes("\\")
  ) {
    throw new TypeError(
      "artifact path must be a non-empty portable relative path",
    );
  }
  const normalized = path.posix.normalize(relative);
  if (
    normalized === ".." ||
    normalized.startsWith("../") ||
    path.posix.isAbsolute(normalized)
  ) {
    throw new TypeError(`artifact path escapes project root: ${relative}`);
  }
  const resolvedRoot = path.resolve(root);
  const target = path.resolve(resolvedRoot, ...normalized.split("/"));
  const prefix = resolvedRoot.endsWith(path.sep)
    ? resolvedRoot
    : `${resolvedRoot}${path.sep}`;
  if (target !== resolvedRoot && !target.startsWith(prefix)) {
    throw new TypeError(`artifact path escapes project root: ${relative}`);
  }
  return target;
}

function isNodeError(error: unknown): error is NodeJS.ErrnoException {
  return error instanceof Error && "code" in error;
}

async function assertNoSymlinkTraversal(
  root: string,
  target: string,
): Promise<void> {
  const resolvedRoot = path.resolve(root);
  const relative = path.relative(resolvedRoot, target);
  let current = resolvedRoot;
  for (const segment of relative.split(path.sep).filter(Boolean)) {
    current = path.join(current, segment);
    try {
      const info = await lstat(current);
      if (info.isSymbolicLink())
        throw new TypeError(
          `refusing to write through symbolic link: ${current}`,
        );
    } catch (error: unknown) {
      if (isNodeError(error) && error.code === "ENOENT") return;
      throw error;
    }
  }
}

async function currentContent(
  target: string,
  artifact: GeneratedArtifact,
): Promise<CurrentArtifactContent> {
  try {
    const info = await lstat(target);
    if (info.isSymbolicLink())
      throw new TypeError(
        `refusing generated output over symbolic link: ${target}`,
      );
    if (!info.isFile())
      throw new TypeError(`generated output target is not a file: ${target}`);
    if (artifact.kind === "text") return await readFile(target, "utf8");
    return await readFile(target);
  } catch (error: unknown) {
    if (isNodeError(error) && error.code === "ENOENT") return null;
    throw error;
  }
}

function binaryEqual(left: Uint8Array, right: Uint8Array): boolean {
  return Buffer.from(left).equals(Buffer.from(right));
}

function contentEqual(
  left: CurrentArtifactContent,
  right: CurrentArtifactContent,
): boolean {
  if (left === null || right === null) return left === right;
  if (typeof left === "string" || typeof right === "string")
    return left === right;
  return binaryEqual(left, right);
}

function contentHash(value: CurrentArtifactContent): string {
  if (value === null) return "missing";
  const hash = createHash("sha256");
  if (typeof value === "string") hash.update(value, "utf8");
  else hash.update(value);
  return `sha256:${hash.digest("hex")}`;
}

type CurrentRead =
  | { readonly ok: CurrentArtifactContent }
  | { readonly failed: unknown };

/**
 * Reads what is on disk for each artifact while the Engine is still rendering, so the comparison that follows
 * the run finds the answers ready. It only reads: nothing is written before the whole set has arrived and been
 * checked for conflicts. A read that fails is kept and raised when the comparison asks for it.
 */
export class CurrentContentPrefetch {
  readonly #root: string;
  readonly #reads = new Map<string, Promise<CurrentRead>>();

  constructor(root: string) {
    this.#root = root;
  }

  start(artifact: GeneratedArtifact): void {
    if (this.#reads.has(artifact.path)) return;
    this.#reads.set(artifact.path, this.#read(artifact));
  }

  async take(artifact: GeneratedArtifact): Promise<CurrentArtifactContent> {
    const read = await (this.#reads.get(artifact.path) ?? this.#read(artifact));
    this.#reads.delete(artifact.path);
    if ("failed" in read) throw read.failed;
    return read.ok;
  }

  async #read(artifact: GeneratedArtifact): Promise<CurrentRead> {
    try {
      const target = resolveSafeProjectPath(this.#root, artifact.path);
      await assertNoSymlinkTraversal(this.#root, target);
      return { ok: await currentContent(target, artifact) };
    } catch (error: unknown) {
      return { failed: error };
    }
  }
}

export async function inspectArtifactChanges(
  root: string,
  artifacts: readonly GeneratedArtifact[],
  prefetch?: CurrentContentPrefetch,
): Promise<readonly ArtifactChange[]> {
  const changes: ArtifactChange[] = [];
  const reader = prefetch ?? new CurrentContentPrefetch(root);
  for (const artifact of artifacts) {
    const current = await reader.take(artifact);
    if (artifact.action === "delete") {
      changes.push(
        new ArtifactChange(
          current === null ? "unchanged" : "delete",
          artifact,
          current,
        ),
      );
    } else if (artifact.ownership === "scaffold" && current !== null) {
      changes.push(new ArtifactChange("skip", artifact, current));
    } else if (current === null) {
      changes.push(new ArtifactChange("create", artifact));
    } else if (
      artifact.kind === "text" &&
      typeof current === "string" &&
      typeof artifact.content === "string" &&
      current === artifact.content
    ) {
      changes.push(new ArtifactChange("unchanged", artifact, current));
    } else if (
      artifact.kind === "binary" &&
      current instanceof Uint8Array &&
      artifact.content instanceof Uint8Array &&
      binaryEqual(current, artifact.content)
    ) {
      changes.push(new ArtifactChange("unchanged", artifact, current));
    } else {
      changes.push(new ArtifactChange("modify", artifact, current));
    }
  }
  return Object.freeze(changes);
}

/**
 * After a deletion, remove the folders it left empty, walking up and stopping at the first folder that
 * still holds anything or at the project root. A cleanup of stale output should not leave empty folders.
 */
async function pruneEmptyParents(root: string, target: string): Promise<void> {
  const resolvedRoot = path.resolve(root);
  let directory = path.dirname(target);
  while (directory.startsWith(`${resolvedRoot}${path.sep}`)) {
    try {
      await rmdir(directory);
    } catch (error: unknown) {
      if (isNodeError(error) && error.code === "ENOENT") {
        directory = path.dirname(directory);
        continue;
      }
      if (
        isNodeError(error) &&
        (error.code === "ENOTEMPTY" || error.code === "EEXIST")
      )
        return;
      throw error;
    }
    directory = path.dirname(directory);
  }
}

export async function applyArtifactChanges(
  root: string,
  changes: readonly ArtifactChange[],
  options: ArtifactApplyOptions = {},
): Promise<readonly ArtifactChange[]> {
  interface PlannedApply {
    readonly change: ArtifactChange;
    readonly target: string;
    readonly before: CurrentArtifactContent;
  }

  const planned: PlannedApply[] = [];
  const conflicts: ManagedArtifactConflict[] = [];
  for (const change of changes) {
    if (change.kind === "unchanged" || change.kind === "skip") continue;
    if (
      change.artifact.ownership === "scaffold" &&
      (change.kind !== "create" || change.currentContent !== null)
    )
      throw new Error("Project-owned files cannot be modified or deleted");
    const target = resolveSafeProjectPath(root, change.artifact.path);
    await assertNoSymlinkTraversal(root, target);
    const before = await currentContent(target, change.artifact);
    if (!contentEqual(before, change.currentContent)) {
      throw new TypeError(
        `generated output precondition failed for ${change.artifact.path}: expected ${contentHash(change.currentContent)}, found ${contentHash(before)}`,
      );
    }
    const baselineDigest = options.baselineDigests?.get(change.artifact.path);
    const desiredContent =
      change.artifact.action === "delete" ? null : change.artifact.content;
    const currentDigest = contentHash(before);
    const desiredDigest = contentHash(desiredContent);
    if (
      change.artifact.ownership === "managed" &&
      baselineDigest !== undefined &&
      currentDigest !== baselineDigest &&
      desiredDigest !== baselineDigest &&
      currentDigest !== desiredDigest
    ) {
      const conflict = Object.freeze({
        path: change.artifact.path,
        artifact: change.artifact.id,
        baselineDigest,
        currentDigest,
        desiredDigest,
      });
      if ((options.conflictResolution ?? "block") === "keep") continue;
      if ((options.conflictResolution ?? "block") === "block") {
        conflicts.push(conflict);
        continue;
      }
    }
    planned.push({
      change,
      target,
      before,
    });
  }
  if (conflicts.length > 0) throw new ManagedArtifactConflictError(conflicts);

  const applied: PlannedApply[] = [];
  try {
    for (const item of planned) {
      const { change, target } = item;
      if (change.kind === "delete") {
        try {
          await unlink(target);
        } catch (error: unknown) {
          if (!(isNodeError(error) && error.code === "ENOENT")) throw error;
        }
        await pruneEmptyParents(root, target);
      } else {
        if (change.artifact.content === null) {
          throw new TypeError(
            `write artifact has no content: ${change.artifact.path}`,
          );
        }
        await mkdir(path.dirname(target), { recursive: true });
        const temporary = path.join(
          path.dirname(target),
          `.dryv-${path.basename(target)}-${randomUUID()}.tmp`,
        );
        try {
          await writeFile(temporary, change.artifact.content, { flag: "wx" });
          if (change.artifact.ownership === "scaffold") {
            // Publish complete bytes exclusively. Another process may have won since inspection.
            await link(temporary, target);
            await unlink(temporary);
          } else {
            await rename(temporary, target);
          }
        } catch (error: unknown) {
          try {
            await unlink(temporary);
          } catch {
            // The temporary file may already have been renamed or never created.
          }
          throw error;
        }
      }
      applied.push(item);
    }
  } catch (error: unknown) {
    for (const item of [...applied].reverse()) {
      try {
        // Creation transfers ownership immediately, including on interrupted apply.
        if (item.change.artifact.ownership === "scaffold") continue;
        const current = await currentContent(item.target, item.change.artifact);
        if (!contentEqual(current, item.change.artifact.content))
          throw new Error("Intervening edit during rollback");
        await restoreArtifactContent(item.target, item.before);
      } catch (rollbackError: unknown) {
        const message =
          rollbackError instanceof Error
            ? rollbackError.message
            : String(rollbackError);
        throw new Error(
          `failed to apply generated files and rollback ${item.change.artifact.path}: ${message}`,
          { cause: error },
        );
      }
    }
    throw error;
  }

  return Object.freeze(applied.map((item) => item.change));
}

async function restoreArtifactContent(
  target: string,
  content: CurrentArtifactContent,
): Promise<void> {
  if (content === null) {
    try {
      await unlink(target);
    } catch (error: unknown) {
      if (!(isNodeError(error) && error.code === "ENOENT")) throw error;
    }
    return;
  }
  await mkdir(path.dirname(target), { recursive: true });
  const temporary = path.join(
    path.dirname(target),
    `.dryv-rollback-${path.basename(target)}-${randomUUID()}.tmp`,
  );
  try {
    await writeFile(temporary, content);
    await rename(temporary, target);
  } catch (error: unknown) {
    try {
      await unlink(temporary);
    } catch {
      // The temporary file may already have been renamed or never created.
    }
    throw error;
  }
}

function colorDiffLine(line: string): string {
  if (line.startsWith("@@")) return chalk.cyan(line);
  if (line.startsWith("+++ ") || line.startsWith("--- "))
    return chalk.bold(line);
  if (line.startsWith("+")) return chalk.green(line);
  if (line.startsWith("-")) return chalk.red(line);
  return line;
}

function byteLength(value: CurrentArtifactContent): number {
  if (value === null) return 0;
  if (typeof value === "string") return Buffer.byteLength(value, "utf8");
  return value.byteLength;
}

export function printArtifactDiffs(changes: readonly ArtifactChange[]): void {
  for (const change of changes) {
    if (change.kind === "skip") {
      console.log(
        `${chalk.dim("SKIP")} ${chalk.bold(change.artifact.path)} ${chalk.dim("— scaffold already exists; owned by the project")}`,
      );
    }
  }
  const relevant = changes.filter(
    (change) => change.kind !== "unchanged" && change.kind !== "skip",
  );
  if (relevant.length === 0) {
    console.log(
      chalk.green("✓ Generated output already matches the workspace."),
    );
    return;
  }

  for (const change of relevant) {
    const artifactPath = change.artifact.path;
    const label =
      change.kind === "create"
        ? chalk.green("CREATE")
        : change.kind === "delete"
          ? chalk.red("DELETE")
          : chalk.yellow("MODIFY");
    console.log(`\n${label} ${chalk.bold(artifactPath)}`);

    if (change.artifact.kind === "binary") {
      console.log(
        chalk.dim(
          `  binary: ${byteLength(change.currentContent)} bytes → ${byteLength(change.artifact.content)} bytes`,
        ),
      );
      continue;
    }
    if (
      change.kind === "delete" &&
      change.currentContent instanceof Uint8Array
    ) {
      console.log(
        chalk.dim(`  deleting ${change.currentContent.byteLength} byte file`),
      );
      continue;
    }

    const current =
      typeof change.currentContent === "string" ? change.currentContent : "";
    const generated =
      change.kind === "delete"
        ? ""
        : typeof change.artifact.content === "string"
          ? change.artifact.content
          : "";
    const patch = createTwoFilesPatch(
      `a/${artifactPath}`,
      `b/${artifactPath}`,
      current,
      generated,
      change.kind === "create" ? "missing" : "current",
      change.kind === "delete" ? "deleted" : "generated",
      { context: 3 },
    );
    for (const line of patch.trimEnd().split("\n"))
      console.log(colorDiffLine(line));
  }

  const count = (kind: ArtifactChangeKind): number =>
    changes.filter((change) => change.kind === kind).length;
  console.log(
    `\n${chalk.bold("Changes:")} ${chalk.green(`${count("create")} create`)}  ${chalk.yellow(`${count("modify")} modify`)}  ${chalk.red(`${count("delete")} delete`)}  ${chalk.dim(`${count("unchanged")} unchanged`)}${count("skip") > 0 ? chalk.dim(`  ${count("skip")} skipped (scaffold)`) : ""}`,
  );
}
