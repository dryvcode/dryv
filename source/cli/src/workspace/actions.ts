/** Apply exact Engine-resolved argv without invoking a shell. */
import { mkdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import chalk from "chalk";
import {
  readProjectClientSettings,
  safeToolingPath,
} from "#root/shared/project-config.js";

import type {
  ActionInvocation,
  ResolvedAction,
} from "#root/src/contracts/api.js";
import { GeneratedArtifact } from "#root/src/contracts/foundation.js";
import { spawnProcess, streamText } from "#root/src/platform/process.js";
import { resolveSafeProjectPath } from "./artifacts.ts";

export interface ActionReporter {
  actionStarted(id: string, destination: string, argv: readonly string[]): void;
  actionSucceeded(id: string, output: string): void;
  actionFailed(id: string, exitCode: number, output: string): void;
}

export class ActionFailure {
  constructor(
    readonly action: ResolvedAction,
    readonly invocation: ActionInvocation,
    readonly exitCode: number,
    readonly output: string,
  ) {
    Object.freeze(this);
  }
}

export class FileActionsResult {
  constructor(
    readonly artifacts: readonly GeneratedArtifact[],
    readonly failures: readonly ActionFailure[],
  ) {
    Object.freeze(this);
  }
}

async function exists(target: string): Promise<boolean> {
  try {
    await stat(target);
    return true;
  } catch {
    return false;
  }
}

async function execute(
  cwd: string,
  action: ResolvedAction,
  invocation: ActionInvocation,
  argv: readonly string[],
  reporter?: ActionReporter,
): Promise<ActionFailure | null> {
  const child = spawnProcess([...argv], {
    cwd,
    stdout: "pipe",
    stderr: "pipe",
  });
  const [exitCode, stdout, stderr] = await Promise.all([
    child.exited,
    streamText(child.stdout),
    streamText(child.stderr),
  ]);
  const output = `${stdout}${stderr}`.trim();
  if (exitCode === 0) {
    reporter?.actionSucceeded(action.id, output);
    return null;
  }
  if (reporter) reporter.actionFailed(action.id, exitCode, output);
  else console.log(chalk.red(`  ${action.id} exited with ${exitCode}`));
  if (!reporter && output) console.log(chalk.dim(output));
  return new ActionFailure(action, invocation, exitCode, output);
}

export async function applyFileActions(
  root: string,
  artifacts: readonly GeneratedArtifact[],
  actions: readonly ResolvedAction[],
  reporter?: ActionReporter,
): Promise<FileActionsResult> {
  const steps = actions.filter(
    (action) => action.stage === "files" && action.invocations.length > 0,
  );
  if (steps.length === 0) return new FileActionsResult(artifacts, []);

  const byPath = new Map(
    artifacts.map((artifact) => [artifact.path, artifact]),
  );
  const paths = [...new Set(steps.flatMap((action) => action.files))].sort();
  const staged = new Set<string>();
  const stagingRelative = `${readProjectClientSettings(root).workspace.path}/staging`;
  const stagingRoot = safeToolingPath(root, stagingRelative);
  await rm(stagingRoot, { recursive: true, force: true });
  const failures: ActionFailure[] = [];
  try {
    for (const file of paths) {
      const artifact = byPath.get(file);
      if (artifact?.kind !== "text" || typeof artifact.content !== "string")
        continue;
      if (
        artifact.ownership === "scaffold" &&
        (await exists(resolveSafeProjectPath(root, file)))
      )
        continue;
      const stagedPath = resolveSafeProjectPath(
        root,
        `${stagingRelative}/${file}`,
      );
      await mkdir(path.dirname(stagedPath), { recursive: true });
      await writeFile(stagedPath, artifact.content, "utf8");
      staged.add(file);
    }
    for (const action of steps) {
      const selected = new Set(action.files.filter((file) => staged.has(file)));
      if (selected.size === 0) continue;
      for (const invocation of action.invocations) {
        const argv = invocation.argv.flatMap((part) =>
          action.files.includes(part)
            ? selected.has(part)
              ? [`${stagingRelative}/${part}`]
              : []
            : [part],
        );
        if (reporter)
          reporter.actionStarted(action.id, action.destination, argv);
        else
          console.log(
            `${chalk.cyan("▸")} ${action.id} (${action.destination})`,
          );
        const failure = await execute(root, action, invocation, argv, reporter);
        if (failure !== null) failures.push(failure);
      }
    }
    const output = new Map<string, string>();
    for (const file of staged) {
      output.set(
        file,
        await readFile(
          resolveSafeProjectPath(root, `${stagingRelative}/${file}`),
          "utf8",
        ),
      );
    }
    return new FileActionsResult(
      artifacts.map((artifact) => {
        const content = output.get(artifact.path);
        return content === undefined
          ? artifact
          : new GeneratedArtifact(
              artifact.id,
              artifact.path,
              artifact.action,
              content,
              artifact.trace,
              artifact.kind,
              artifact.ownership,
              artifact.pack,
              artifact.artifact,
              artifact.role,
            );
      }),
      failures,
    );
  } finally {
    await rm(stagingRoot, { recursive: true, force: true });
  }
}

export async function runFinalActions(
  root: string,
  actions: readonly ResolvedAction[],
  reporter?: ActionReporter,
): Promise<readonly ActionFailure[]> {
  const failures: ActionFailure[] = [];
  for (const action of actions.filter((item) => item.stage === "final")) {
    const cwd = resolveSafeProjectPath(root, action.directory);
    for (const invocation of action.invocations) {
      if (reporter)
        reporter.actionStarted(action.id, action.destination, invocation.argv);
      else
        console.log(`${chalk.cyan("▸")} ${action.id} (${action.destination})`);
      const failure = await execute(
        cwd,
        action,
        invocation,
        invocation.argv,
        reporter,
      );
      if (failure !== null) failures.push(failure);
    }
  }
  return failures;
}
