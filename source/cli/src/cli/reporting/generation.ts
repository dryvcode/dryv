import { appendFileSync } from "node:fs";

import chalk from "chalk";
import { createTwoFilesPatch } from "diff";
import { highlight, highlightLine } from "#root/src/cli/highlight.js";
import { machineResult } from "#root/src/cli/machine.js";
import {
  clearStatus,
  duration,
  fileLink,
  isInteractive,
  plural,
  showStatus,
} from "#root/src/cli/style.js";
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
  readonly root?: string;
}

interface JsonEvent {
  readonly type: string;
  readonly [key: string]: unknown;
}

export class GenerationReporter {
  readonly #events: JsonEvent[] = [];
  #logPath: string | null = null;
  readonly #started = performance.now();
  readonly #warnings: Diagnostic[] = [];
  readonly #ran = new Map<string, Set<string>>();
  #files = 0;
  #destination = "";
  #command = "";

  constructor(readonly options: ReporterOptions) {}

  get json(): boolean {
    return this.options.mode === "json";
  }

  get quiet(): boolean {
    return this.options.mode === "quiet";
  }

  #out(message: string): void {
    if (this.json || this.quiet) return;
    clearStatus();
    console.log(this.options.color ? message : stripAnsi(message));
  }

  #err(message: string): void {
    if (this.json) return;
    clearStatus();
    console.error(this.options.color ? message : stripAnsi(message));
  }

  #status(message: string): void {
    if (!this.json && !this.quiet) showStatus(message);
  }

  /** One line for the actions that succeeded since the last flush. */
  #flushActions(label: string): void {
    if (this.#ran.size === 0) return;
    const names = [...this.#ran].map(([id, destinations]) =>
      destinations.size === 1 ? `${id} (${[...destinations][0]})` : id,
    );
    this.#ran.clear();
    this.#out(`${chalk.green("✓")} ${label.padEnd(10)} ${names.join(", ")}`);
  }

  #flushWarnings(): void {
    if (this.#warnings.length === 0) return;
    const count = this.#warnings.length;
    this.#warnings.length = 0;
    this.#out(
      `${chalk.yellow("!")} ${plural(count, "warning")} ${chalk.dim("· -v to show")}`,
    );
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
    this.#files = snapshot.files.length;
    this.#status(`reading ${plural(snapshot.files.length, "file")}`);
    if (this.options.verbose) {
      const mb = snapshot.byteLength / (1024 * 1024);
      this.#out(
        chalk.dim(
          `loaded ${snapshot.files.length} files (${mb.toFixed(2)} MiB) from ${snapshot.source}, skipped ${snapshot.skipped.length}`,
        ),
      );
    }
  }

  pack(pack: string, sourceType: string, path: string, digest: string): void {
    this.event("pack.materialized", { pack, sourceType, path, digest });
    this.#status(`preparing pack ${pack}`);
    if (this.options.verbose)
      this.#out(
        chalk.dim(
          `pack ${pack}  ${sourceType} -> ${path}  ${digest.slice(0, 20)}...`,
        ),
      );
  }

  authoring(implementation: string, compilerVersion: string): void {
    this.event("authoring.compiler", { implementation, compilerVersion });
    this.#status(`compiling with ${implementation}`);
    if (this.options.verbose)
      this.#out(
        chalk.dim(`author ${implementation}  compiler ${compilerVersion}`),
      );
  }

  authoringAccepted(itemCount: number, digest: string): void {
    this.event("authoring.accepted", { itemCount, digest });
    this.#out(
      `${chalk.green("✓")} ${"inputs".padEnd(10)} ${plural(this.#files, "file")} ${chalk.dim("·")} ${plural(itemCount, "record")}${this.options.verbose ? chalk.dim(` · ${digest.slice(0, 20)}...`) : ""}`,
    );
    this.#status("rendering");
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
    if (diagnostic.severity !== "error" && !this.options.verbose) {
      if (!this.json && !this.quiet) this.#warnings.push(diagnostic);
      return;
    }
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
    this.#status(`running ${id} (${destination})`);
    this.#destination = destination;
    if (this.options.verbose)
      this.#out(
        `${chalk.cyan(">")} ${id} (${destination}) ${chalk.dim(renderArgvPreview(argv, true))}`,
      );
    this.#command = `${argv.slice(0, 2).join(" ")}${argv.length > 2 ? ` … ${plural(argv.length - 2, "more argument")}` : ""}`;
  }

  actionSucceeded(id: string, output: string): void {
    this.event("action.succeeded", { id, output });
    this.#writeActionLog(id, 0, output);
    const destinations = this.#ran.get(id) ?? new Set<string>();
    destinations.add(this.#destination);
    this.#ran.set(id, destinations);
    if (this.options.verbose)
      for (const line of renderOutputExcerpt(output, 20))
        this.#out(chalk.dim(`  ${line}`));
  }

  actionFailed(id: string, exitCode: number, output: string): void {
    this.event("action.failed", { id, exitCode, output });
    this.#writeActionLog(id, exitCode, output);
    this.#err(
      `${chalk.red("✖")} ${id} exited with ${exitCode}${this.#command ? chalk.dim(` · ${this.#command}`) : ""}`,
    );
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
    this.#flushActions("formatted");
    this.#flushWarnings();
    for (const line of renderDiffs(
      changes,
      this.options.verbose,
      this.options.diffMode,
      this.options.root,
    ))
      this.#out(line);
  }

  showDiff(changes: readonly ArtifactChange[]): void {
    for (const line of renderDiffs(changes, false, "full", this.options.root))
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
    this.#flushActions("ran");
    this.#flushWarnings();
    clearStatus();
    const line = verdictLine(
      status,
      result,
      duration(performance.now() - this.#started),
    );
    console.log(this.options.color ? line : stripAnsi(line));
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

function verdictLine(
  status: string,
  result: Record<string, unknown>,
  elapsed: string,
): string {
  const pending = typeof result.pending === "number" ? result.pending : 0;
  const time = chalk.dim(` · ${elapsed}`);
  const next = chalk.cyan("dryv generate --yes");
  switch (status) {
    case "ok":
      return `${chalk.green("✓")} up to date${time}`;
    case "applied":
      return `${chalk.green("✓")} ${pending > 0 ? `applied ${plural(pending, "change")}` : "up to date"}${time}`;
    case "dry-run":
      return `${chalk.yellow("!")} ${plural(pending, "change")} pending, nothing written${time}`;
    case "changes-pending":
    case "not-applied":
      return `${chalk.yellow("!")} ${pending > 0 ? `${plural(pending, "change")} pending` : "final actions not run"}${time}\n${chalk.cyan("→")} ${next}`;
    case "conflict":
      return `${chalk.red("✖")} conflict with manual edits, nothing written${time}`;
    case "failed":
      return `${chalk.red("✖")} failed${time}`;
    default:
      return `${chalk.yellow("!")} ${status.replaceAll("-", " ")}${time}`;
  }
}

function colorDiffLine(line: string, artifactPath: string): string {
  if (line.startsWith("@@")) return chalk.cyan(line);
  if (line.startsWith("+++ ") || line.startsWith("--- "))
    return chalk.bold(line);
  if (line.startsWith("+"))
    return `${chalk.green("+")}${highlightLine(line.slice(1), artifactPath)}`;
  if (line.startsWith("-")) return chalk.red(line);
  return ` ${highlight(line.slice(1), artifactPath)}`;
}

const STAT_LIMIT = 8;
const MARKS = {
  create: chalk.green("+"),
  modify: chalk.yellow("~"),
  delete: chalk.red("-"),
} as const;

function renderDiffs(
  changes: readonly ArtifactChange[],
  verbose: boolean,
  diffMode: DiffMode,
  root?: string,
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
  if (relevant.length === 0) return lines;

  const counts = countChanges(changes);
  const summary = [
    counts.create > 0 ? chalk.green(`${counts.create} create`) : "",
    counts.modify > 0 ? chalk.yellow(`${counts.modify} modify`) : "",
    counts.delete > 0 ? chalk.red(`${counts.delete} delete`) : "",
    counts.unchanged > 0 ? chalk.dim(`${counts.unchanged} unchanged`) : "",
  ]
    .filter((part) => part !== "")
    .join(chalk.dim(" · "));

  if (diffMode !== "full") {
    const limit = diffMode === "stat" ? STAT_LIMIT : relevant.length;
    for (const change of relevant.slice(0, limit))
      lines.push(
        `${MARKS[change.kind as keyof typeof MARKS]} ${fileLink(change.artifact.path, root)}`,
      );
    if (relevant.length > limit)
      lines.push(chalk.dim(`  +${relevant.length - limit} more`));
    lines.push(summary);
    return lines;
  }

  for (const change of relevant) {
    const artifactPath = change.artifact.path;
    lines.push(
      `\n${MARKS[change.kind as keyof typeof MARKS]} ${chalk.bold(fileLink(artifactPath, root))}`,
    );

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
        .filter((line) => !/^=+$/.test(line))
        .map((line) => colorDiffLine(line, artifactPath)),
    );
  }

  lines.push(`\n${summary}`);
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

/**
 * Feedback while artifacts stream in, on the shared status line (only on a terminal), and an optional callback
 * for each completed artifact.
 */
export function liveArtifactProgress(
  enabled: boolean,
  onArtifact?: (artifact: GeneratedArtifact) => void,
): ArtifactProgress | undefined {
  const show = enabled && isInteractive(process.stderr);
  if (!show && onArtifact === undefined) return undefined;
  return {
    received(count, artifact) {
      if (artifact !== undefined) onArtifact?.(artifact);
      if (show) showStatus(`rendering · ${plural(count, "file")}`);
    },
    finished() {
      if (show) clearStatus();
    },
  };
}
