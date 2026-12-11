import chalk from "chalk";
import type { AuthoringBuildReference } from "#root/src/api/client.js";
import { connectProjectSession } from "#root/src/api/project-session.js";
import {
  prepareRuntimeForOperation,
  type SourceAuthoringBuild,
} from "#root/src/authoring/build.js";
import {
  runtimeIrOutputFromUsage,
  validateRuntimeIrOutputs,
  writeRuntimeIrBuild,
} from "#root/src/authoring/ir-output.js";
import { printMachineResult } from "#root/src/cli/machine.js";
import { loadDryvWorkspace } from "#root/src/workspace/loader.js";
import {
  type BuildCommandOptions,
  closeProjectConnection,
  optionsWithResolvedApi,
  preparationOptions,
} from "./shared.ts";
import { ensureTrustedForCommand } from "./trust.ts";

export async function runBuild(options: BuildCommandOptions): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const snapshot = await loadDryvWorkspace(options.root);
  const connected = await connectProjectSession(options.api, snapshot.root, {});
  let build: AuthoringBuildReference | null = null;
  let sourceBuilds: readonly SourceAuthoringBuild[] = [];
  try {
    const prepared = await prepareRuntimeForOperation(
      connected.client,
      snapshot,
      preparationOptions(options),
    );
    build = prepared.build;
    sourceBuilds = prepared.sourceBuilds;
    if (build === null) {
      throw new Error(
        "Dryv source is already canonical Runtime IR; build requires authored source.",
      );
    }
    const output = await runtimeIrOutputFromUsage(
      snapshot.root,
      {
        ...(options.irOut === undefined ? {} : { out: options.irOut }),
        ...(options.irName === undefined ? {} : { name: options.irName }),
        formats: options.irFormat,
      },
      build.source,
    );
    const exports = [{ build, output }];
    for (const entry of sourceBuilds) {
      exports.push({
        build: entry.build,
        output: await runtimeIrOutputFromUsage(snapshot.root, {}, entry.source),
      });
    }
    await validateRuntimeIrOutputs(
      snapshot.root,
      exports.map((entry) => entry.output),
    );
    const files = [];
    for (const entry of exports) {
      files.push(
        ...(await writeRuntimeIrBuild(
          options.api,
          snapshot.root,
          entry.build.sessionId,
          entry.build.buildId,
          entry.output,
        )),
      );
    }
    if (options.json) {
      printMachineResult("build", "completed", {
        files,
        apiResolution: resolved.apiResolution,
      });
    } else {
      for (const file of files)
        console.log(`${chalk.green("✓")} ${file.format} ${file.path}`);
      console.log(chalk.green("✓ Built Runtime IR."));
    }
  } finally {
    await closeProjectConnection(
      connected.client,
      connected.session,
      build,
      sourceBuilds,
    );
  }
  if (options.json) {
    return;
  }
}
