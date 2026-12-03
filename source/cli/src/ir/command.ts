import { randomUUID } from "node:crypto";
import { mkdir, rename, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import chalk from "chalk";
import { type Command, Option } from "commander";
import {
  projectApiUrl,
  readProjectClientSettings,
  safeToolingPath,
} from "#root/shared/project-config.js";

import { connectProjectSession } from "#root/src/api/project-session.js";
import {
  prepareRuntimeForOperation,
  type SourceAuthoringBuild,
} from "#root/src/authoring/build.js";
import { downloadRuntimeIr } from "#root/src/authoring/ir-output.js";
import { DEFAULT_API_URL } from "#root/src/cli/defaults.js";
import { loadDryvWorkspace } from "#root/src/workspace/loader.js";
import {
  requireWorkspaceTrust,
  WorkspaceTrustRequired,
} from "#root/src/workspace/trust.js";

export type RuntimeIrFormat = "yaml" | "json" | "jsonl";

interface IrBuildOptions {
  readonly api: string;
  readonly root: string;
  readonly yes: boolean;
  readonly format: RuntimeIrFormat;
  readonly all: boolean;
  readonly out?: string;
  readonly apiExplicit?: boolean;
}

const ALL_FORMATS: readonly RuntimeIrFormat[] = ["yaml", "json", "jsonl"];

function resolvedCommandOptions<T extends object>(
  _options: T,
  command: Command,
): T {
  const parent = command.parent?.parent?.opts<Record<string, unknown>>() ?? {};
  const local = command.opts<Record<string, unknown>>();
  const resolved: Record<string, unknown> = { ...parent, ...local };

  for (const key of ["api", "root", "yes"] as const) {
    const parentSource = command.parent?.parent?.getOptionValueSource(key);
    const localSource = command.getOptionValueSource(key);
    if (
      parentSource === "cli" &&
      (localSource === "default" || localSource === undefined)
    ) {
      resolved[key] = parent[key];
    }
  }

  return resolved as T;
}

function outputDirectory(root: string, value: string): string {
  if (path.isAbsolute(value)) {
    throw new TypeError("IR output directory must be project-relative");
  }
  const absolute = path.resolve(root, value);
  const relative = path.relative(root, absolute);
  if (
    relative === ".." ||
    relative.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relative)
  ) {
    throw new TypeError(
      "IR output directory must stay inside the project root",
    );
  }
  return absolute;
}

async function atomicWrite(
  directory: string,
  filename: string,
  content: Uint8Array,
): Promise<void> {
  await mkdir(directory, { recursive: true });
  const temporary = path.join(directory, `.${filename}.${randomUUID()}.tmp`);
  try {
    await writeFile(temporary, content);
    await rename(temporary, path.join(directory, filename));
  } finally {
    await rm(temporary, { force: true });
  }
}

async function runIrBuild(options: IrBuildOptions): Promise<void> {
  try {
    await requireWorkspaceTrust(options.root);
  } catch (error: unknown) {
    if (error instanceof WorkspaceTrustRequired) {
      console.error(chalk.red("DRYV_TRUST_REQUIRED"));
      console.error(`  Workspace: ${error.status.canonicalPath}`);
      console.error(
        "  This workspace is not trusted for project-controlled Dryv execution.",
      );
      console.error("  Run: dryv trust --root <path>");
      process.exitCode = 2;
      return;
    }
    throw error;
  }
  const snapshot = await loadDryvWorkspace(options.root);
  const endpoint = projectApiUrl(
    snapshot.root,
    options.apiExplicit ? options.api : undefined,
    DEFAULT_API_URL,
  );
  const connected = await connectProjectSession(endpoint, snapshot.root);
  let build: { readonly sessionId: string; readonly buildId: string } | null =
    null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];

  try {
    const prepared = await prepareRuntimeForOperation(
      connected.client,
      snapshot,
      {
        yes: options.yes,
      },
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    if (build === null) {
      throw new Error(
        "Dryv source is already canonical Runtime IR; 'dryv ir build' compiles authored sources into portable IR artifacts.",
      );
    }

    const configuredOutput =
      options.out ??
      `${readProjectClientSettings(snapshot.root).workspace.path}/ir`;
    const directory = outputDirectory(snapshot.root, configuredOutput);
    safeToolingPath(
      snapshot.root,
      path.relative(snapshot.root, directory).split(path.sep).join("/"),
    );
    const formats = options.all ? ALL_FORMATS : [options.format];
    for (const format of formats) {
      const filename = `dryv.ir.${format}`;
      const content = await downloadRuntimeIr(
        endpoint,
        build.sessionId,
        build.buildId,
        format,
      );
      await atomicWrite(directory, filename, content);
      console.log(
        `${chalk.green("✓")} ${path.relative(snapshot.root, path.join(directory, filename))}`,
      );
    }
  } finally {
    for (const entry of sourceBuilds) {
      try {
        await connected.client.discardAuthoring(
          entry.build.sessionId,
          entry.build.buildId,
        );
      } catch {
        // Export is non-consuming; discard releases the completed build after files are written.
      }
    }
    if (build !== null) {
      try {
        await connected.client.discardAuthoring(build.sessionId, build.buildId);
      } catch {
        // Export is non-consuming; discard releases the completed build after files are written.
      }
    }
    connected.client.clearActivity();
    await connected.session.close();
  }
}

export function registerIrCommands(program: Command): void {
  const ir = program
    .command("ir")
    .description("build and inspect portable canonical Runtime IR");

  ir.command("build")
    .description("compile authored source and write canonical Runtime IR files")
    .option("--api <url>", "Dryv API base URL", DEFAULT_API_URL)
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--yes",
      "approve requested environment changes without prompting",
      false,
    )
    .addOption(
      new Option("--format <format>", "Runtime IR representation")
        .choices(["yaml", "json", "jsonl"])
        .default("yaml"),
    )
    .option("--all", "write YAML, JSON, and JSONL representations", false)
    .option(
      "--out <path>",
      "project-relative output directory (defaults to workspace.path/ir)",
    )
    .action(async (options: IrBuildOptions, command: Command) => {
      await runIrBuild(resolvedCommandOptions(options, command));
    });
}
