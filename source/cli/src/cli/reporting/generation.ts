import { appendFileSync } from "node:fs";

import chalk from "chalk";
import { createTwoFilesPatch } from "diff";
import { machineResult } from "#root/src/cli/machine.js";
import type {
  Diagnostic,
  GeneratedArtifact,
} from "#root/src/contracts/foundation.js";
import type {
  ArtifactChange,
  ArtifactChangeKind,
  ArtifactProgress,
  ConflictResolution,
  CurrentArtifactContent,
} from "#root/src/workspace/artifacts.js";
import type { DriftFact } from "#root/src/workspace/drift.js";
import type { WorkspaceSnapshot } from "#root/src/workspace/loader.js";

export type OutputMode = "rich" | "plain" | "json" | "quiet";
export type DiffMode = "stat" | "names" | "full";

export function reportedConflicts(
  conflicts: readonly DriftFact[],
  resolution: ConflictResolution | undefined,
): readonly DriftFact[] {
  return resolution === "overwrite" ? [] : conflicts;
}

export interface ReporterOptions {
  readonly mode: OutputMode;
  readonly verbose: boolean;
  readonly color: boolean;
  readonly diffMode: DiffMode;
}

interface JsonEvent {
  readonly type: string;
  readonly [key: string]: unknown;
}

export class GenerationReporter {
  readonly #events: JsonEvent[] = [];
  #logPath: string | null = null;

  constructor(readonly options: ReporterOptions) {}

  get json(): boolean {
    return this.options.mode === "json";
  }

  get quiet(): boolean {
    return this.options.mode === "quiet";
  }

  #out(message: string): void {
    if (this.json || this.quiet) return;
    console.log(this.options.color ? message : stripAnsi(message));
  }

  #err(message: string): void {
    if (this.json) return;
    console.error(this.options.color ? message : stripAnsi(message));
  }

  event(type: string, payload: Record<string, unknown> = {}): void {
    if (this.json) this.#events.push({ type, ...payload });
  }

  setLogPath(path: string): void {
    this.#logPath = path;
    this.event("log.path", { path });
  }

  workspace(snapshot: WorkspaceSnapshot): void {
    const mb = snapshot.byteLength / (1024 * 1024);
    this.event("workspace.loaded", {
      files: snapshot.files.length,
      bytes: snapshot.byteLength,
      source: snapshot.source,
      skipped: snapshot.skipped.length,
    });
    this.#out(
      chalk.dim(
        `Loaded ${snapshot.files.length} text files (${mb.toFixed(2)} MiB) from ${snapshot.source}.`,
      ),
    );
    if (snapshot.skipped.length > 0) {
      this.#out(
        chalk.dim(
          `Skipped ${snapshot.skipped.length} non-text/unsupported files. Use ignore in dryv.yaml to control workspace upload.`,
        ),
      );
    }
  }

  pack(pack: string, sourceType: string, path: string, digest: string): void {
    this.event("pack.materialized", { pack, sourceType, path, digest });
    this.#out(
      chalk.dim(
        `pack ${pack}  ${sourceType} -> ${path}  ${digest.slice(0, 20)}...`,
      ),
    );
  }

  authoring(implementation: string, compilerVersion: string): void {
    this.event("authoring.compiler", { implementation, compilerVersion });
    this.#out(
      `${chalk.dim("author")} ${implementation}  ${chalk.dim("compiler")} ${compilerVersion}`,
    );
  }

  authoringAccepted(itemCount: number, digest: string): void {
    this.event("authoring.accepted", { itemCount, digest });
    this.#out(
      chalk.green(
        `✓ Canonical Runtime IR accepted (${itemCount} records, ${digest.slice(0, 20)}...)`,
      ),
    );
  }

  generationStarted(requestId: string): void {
    this.event("generation.started", { requestId });
    if (this.options.verbose)
      this.#out(chalk.dim(`Generation ${requestId} started.`));
  }

  generationFinished(seconds: number): void {
    this.event("generation.finished", { seconds });
    if (this.options.verbose)
      this.#out(chalk.dim(`Generation finished in ${seconds.toFixed(1)}s.`));
  }

  diagnostic(diagnostic: Diagnostic): void {
    this.event("diagnostic", {
      severity: diagnostic.severity,
      code: diagnostic.code,
      message: diagnostic.message,
      source: diagnostic.source,
      location: diagnostic.location,
    });
    const color =
      diagnostic.severity === "error"
        ? chalk.red
        : diagnostic.severity === "warning"
          ? chalk.yellow
          : chalk.blue;
    const location = diagnostic.location
      ? ` ${chalk.dim(`${diagnostic.location.path}${diagnostic.location.line ? `:${diagnostic.location.line}${diagnostic.location.column ? `:${diagnostic.location.column}` : ""}` : ""}`)}`
      : "";
    this.#err(
      `${color(diagnostic.severity.toUpperCase())} ${chalk.bold(diagnostic.code)}${location}`,
    );
    this.#err(`  ${diagnostic.message} ${chalk.dim(`(${diagnostic.source})`)}`);
  }

  actionStarted(
    id: string,
    destination: string,
    argv: readonly string[],
  ): void {
    this.event("action.started", { id, destination, argv });
    this.#out(
      `${chalk.cyan(">")} ${id} (${destination}) ${chalk.dim(renderArgvPreview(argv, this.options.verbose))}`,
    );
  }

  actionSucceeded(id: string, output: string): void {
    this.event("action.succeeded", { id, output });
    this.#writeActionLog(id, 0, output);
    const excerpt = renderOutputExcerpt(output, this.options.verbose ? 20 : 3);
    if (excerpt.length > 0) {
      for (const line of excerpt) this.#out(chalk.dim(`  ${line}`));
    }
  }

  actionFailed(id: string, exitCode: number, output: string): void {
    this.event("action.failed", { id, exitCode, output });
    this.#writeActionLog(id, exitCode, output);
    this.#err(chalk.red(`  ${id} exited with ${exitCode}`));
    const excerpt = renderOutputExcerpt(output, this.options.verbose ? 40 : 8);
    for (const line of excerpt) this.#err(chalk.dim(`  ${line}`));
    if (this.#logPath !== null && output.trim() !== "") {
      this.#err(chalk.dim(`  full output -> ${this.#logPath}`));
    }
  }

  changes(changes: readonly ArtifactChange[]): void {
    const counts = countChanges(changes);
    this.event("changes", counts);
    if (this.quiet || this.json) return;
    for (const line of renderDiffs(
      changes,
      this.options.verbose,
      this.options.diffMode,
    ))
      this.#out(line);
  }

  note(message: string): void {
    this.#out(message);
  }

  success(message: string): void {
    if (!this.json) this.#out(`${chalk.green("✓")} ${message}`);
  }

  verdict(result: Record<string, unknown>): void {
    const status =
      typeof result.status === "string" ? result.status : "complete";
    if (this.json) {
      const code = typeof result.code === "string" ? result.code : null;
      const { code: _code, ...payload } = result;
      console.log(
        JSON.stringify(
          machineResult(
            "generate",
            status,
            { events: this.#events, result: payload },
            code,
          ),
          null,
          2,
        ),
      );
      return;
    }
    console.log(`dryv result: ${status}`);
  }

  #writeActionLog(id: string, exitCode: number, output: string): void {
    if (this.#logPath === null) return;
    appendFileSync(
      this.#logPath,
      `\n[action ${id}] exit=${exitCode}\n${output}${output.endsWith("\n") || output === "" ? "" : "\n"}`,
      "utf8",
    );
  }
}

function countChanges(
  changes: readonly ArtifactChange[],
): Record<ArtifactChangeKind, number> {
  return {
    create: changes.filter((change) => change.kind === "create").length,
    modify: changes.filter((change) => change.kind === "modify").length,
    delete: changes.filter((change) => change.kind === "delete").length,
    unchanged: changes.filter((change) => change.kind === "unchanged").length,
    skip: changes.filter((change) => change.kind === "skip").length,
  };
}

function byteLength(value: CurrentArtifactContent): number {
  if (value === null) return 0;
  if (typeof value === "string") return Buffer.byteLength(value, "utf8");
  return value.byteLength;
}

function colorDiffLine(line: string, artifactPath: string): string {
  if (line.startsWith("@@")) return chalk.cyan(line);
  if (line.startsWith("+++ ") || line.startsWith("--- "))
    return chalk.bold(line);
  if (line.startsWith("+"))
    return chalk.green(formatDiffPayload(line, artifactPath));
  if (line.startsWith("-"))
    return chalk.red(formatDiffPayload(line, artifactPath));
  return line;
}

function formatDiffPayload(line: string, artifactPath: string): string {
  if (!isKnownSourceFile(artifactPath) || line.length <= 1) return line;
  return `${line[0]}${highlightSource(line.slice(1))}`;
}

function renderDiffs(
  changes: readonly ArtifactChange[],
  verbose: boolean,
  diffMode: DiffMode,
): readonly string[] {
  const lines: string[] = [];
  const skipped = changes.filter((change) => change.kind === "skip");
  if (verbose) {
    for (const change of skipped) {
      lines.push(
        `${chalk.dim("SKIP")} ${chalk.bold(change.artifact.path)} ${chalk.dim("- scaffold already exists; owned by the project")}`,
      );
    }
  } else if (skipped.length > 0) {
    lines.push(
      chalk.dim(
        `${skipped.length} project-owned scaffold file${skipped.length === 1 ? "" : "s"} untouched.`,
      ),
    );
  }

  const relevant = changes.filter(
    (change) => change.kind !== "unchanged" && change.kind !== "skip",
  );
  if (relevant.length === 0) {
    lines.push(
      chalk.green("✓ Generated output already matches the workspace."),
    );
    return lines;
  }

  const counts = countChanges(changes);
  lines.push(
    `${chalk.bold("Changes:")} ${chalk.green(`${counts.create} create`)}  ${chalk.yellow(`${counts.modify} modify`)}  ${chalk.red(`${counts.delete} delete`)}  ${chalk.dim(`${counts.unchanged} unchanged`)}${counts.skip > 0 ? chalk.dim(`  ${counts.skip} project-owned`) : ""}`,
  );

  if (diffMode === "stat") {
    for (const kind of ["create", "modify", "delete"] as const) {
      const items = relevant.filter((change) => change.kind === kind);
      if (items.length === 0) continue;
      const preview = items
        .slice(0, 5)
        .map((change) => change.artifact.path)
        .join(", ");
      const remaining = items.length > 5 ? `, +${items.length - 5} more` : "";
      lines.push(`  ${kind}: ${preview}${remaining}`);
    }
    return lines;
  }

  if (diffMode === "names") {
    for (const change of relevant)
      lines.push(`${change.kind.toUpperCase()} ${change.artifact.path}`);
    return lines;
  }

  for (const change of relevant) {
    const artifactPath = change.artifact.path;
    const label =
      change.kind === "create"
        ? chalk.green("CREATE")
        : change.kind === "delete"
          ? chalk.red("DELETE")
          : chalk.yellow("MODIFY");
    lines.push(`\n${label} ${chalk.bold(artifactPath)}`);

    if (change.artifact.kind === "binary") {
      lines.push(
        chalk.dim(
          `  binary: ${byteLength(change.currentContent)} bytes -> ${byteLength(change.artifact.content)} bytes`,
        ),
      );
      continue;
    }
    if (
      change.kind === "delete" &&
      change.currentContent instanceof Uint8Array
    ) {
      lines.push(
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
    lines.push(
      ...patch
        .trimEnd()
        .split("\n")
        .map((line) => colorDiffLine(line, artifactPath)),
    );
  }

  lines.push(
    chalk.dim("\nUse --diff=stat or --diff=names for bounded output."),
  );
  return lines;
}

function stripAnsi(value: string): string {
  // biome-ignore lint/suspicious/noControlCharactersInRegex: Match the ESC byte in ANSI color sequences.
  return value.replace(/\u001B\[[0-9;]*m/g, "");
}

export function renderArgvPreview(
  argv: readonly string[],
  verbose = false,
): string {
  if (argv.length === 0) return "<empty argv>";
  if (verbose || argv.length <= 8) return argv.map(quoteArg).join(" ");
  const [executable, subcommand, ...rest] = argv;
  const preview = [executable, subcommand, ...rest.slice(0, 5)].filter(
    (item): item is string => item !== undefined,
  );
  return `${preview.map(quoteArg).join(" ")} ... +${argv.length - preview.length} args`;
}

export function renderOutputExcerpt(
  output: string,
  maxLines: number,
): readonly string[] {
  if (output.trim() === "") return [];
  const lines = output.trimEnd().split(/\r?\n/);
  if (lines.length <= maxLines) return Object.freeze(lines);
  return Object.freeze([
    ...lines.slice(0, maxLines),
    `... ${lines.length - maxLines} more line${lines.length - maxLines === 1 ? "" : "s"}`,
  ]);
}

function quoteArg(value: string): string {
  if (/^[A-Za-z0-9_./:@=-]+$/.test(value)) return value;
  return JSON.stringify(value);
}

function isKnownSourceFile(path: string): boolean {
  return /\.(ts|tsx|js|jsx|py|json|ya?ml|dart|java|go|rs)$/.test(path);
}

function highlightSource(line: string): string {
  return line.replace(
    /\b(export|class|interface|type|enum|def|class|const|let|final|public|func|fn)\b/g,
    (value) => chalk.cyan(value),
  );
}

/**
 * Feedback while artifacts stream in: a throttled single-line counter on stderr (only on a terminal), and an
 * optional callback for each completed artifact.
 */
export function liveArtifactProgress(
  enabled: boolean,
  onArtifact?: (artifact: GeneratedArtifact) => void,
): ArtifactProgress | undefined {
  const show = enabled && process.stderr.isTTY;
  if (!show && onArtifact === undefined) return undefined;
  let last = 0;
  let lineOpen = false;
  return {
    received(count, artifact) {
      if (artifact !== undefined) onArtifact?.(artifact);
      if (!show) return;
      const now = performance.now();
      if (now - last < 100) return;
      last = now;
      lineOpen = true;
      process.stderr.write(`\r  received ${count} artifacts`);
    },
    interrupt() {
      if (lineOpen) process.stderr.write("\n");
      lineOpen = false;
    },
    finished(count) {
      if (show && last > 0)
        process.stderr.write(`\r\x1b[K  received ${count} artifacts\n`);
    },
  };
}
