import { randomUUID } from "node:crypto";
import { createInterface } from "node:readline/promises";

import chalk from "chalk";

import type {
  AuthoringBuildReference,
  DryvApiClient,
} from "#root/src/api/client.js";
import { connectProjectSession } from "#root/src/api/project-session.js";
import type { PrepareResultWire } from "#root/src/contracts/environment.js";
import { LocalEnvironmentExecutor } from "#root/src/environment/local.js";
import { prepareAuthoringEnvironment } from "#root/src/environment/prepare.js";
import {
  loadDryvWorkspace,
  type WorkspaceSnapshot,
} from "#root/src/workspace/loader.js";
import { runAuthoringCompiler } from "./runner.ts";

export interface AuthoringReporter {
  authoring(implementation: string, compilerVersion: string): void;
  authoringAccepted(itemCount: number, digest: string): void;
  success(message: string): void;
  note(message: string): void;
}

export interface BuildAuthoringOptions {
  readonly apiUrl: string;
  readonly root: string;
  readonly yes?: boolean;
  readonly input?: boolean;
  readonly reporter?: AuthoringReporter;
}

export interface SourceAuthoringBuild {
  readonly source: string;
  readonly build: AuthoringBuildReference;
}

export interface RuntimePreparation {
  readonly build: AuthoringBuildReference | null;
  readonly sourceBuilds: readonly SourceAuthoringBuild[];
}

async function approveMutation(
  reason: string,
  automaticallyApprove: boolean,
  inputAllowed: boolean,
): Promise<boolean> {
  if (automaticallyApprove) return true;
  if (!inputAllowed || !process.stdin.isTTY || !process.stdout.isTTY)
    return false;
  const prompt = createInterface({
    input: process.stdin,
    output: process.stdout,
  });
  try {
    const answer = await prompt.question(
      `${reason}\nAllow Dryv to modify project dependencies? [y/N] `,
    );
    return (
      answer.trim().toLowerCase() === "y" ||
      answer.trim().toLowerCase() === "yes"
    );
  } finally {
    prompt.close();
  }
}

export async function prepareRuntimeForOperation(
  client: DryvApiClient,
  snapshot: WorkspaceSnapshot,
  options: {
    readonly yes?: boolean;
    readonly input?: boolean;
    readonly reporter?: AuthoringReporter;
  } = {},
): Promise<RuntimePreparation> {
  const executor = new LocalEnvironmentExecutor({
    root: snapshot.root,
    approveMutation: async (reason) =>
      await approveMutation(
        reason,
        options.yes === true,
        options.input !== false,
      ),
  });

  const prepared = await prepareAuthoringEnvironment(
    client,
    snapshot,
    executor,
  );
  const sourcePlans = Object.entries(
    prepared.result.authoringSources ?? {},
  ).sort(([left], [right]) => left.localeCompare(right));
  const attempted: AuthoringBuildReference[] = [];
  const compileOne = async (
    plan: NonNullable<PrepareResultWire["authoring"]>,
    buildId: string,
    label: string | null,
  ): Promise<AuthoringBuildReference> => {
    attempted.push({ sessionId: prepared.sessionId, buildId });
    if (options.reporter)
      options.reporter.authoring(plan.implementation, plan.compilerVersion);
    else
      console.log(
        `${chalk.dim("author")} ${plan.implementation}${label === null ? "" : `  ${chalk.dim("source")} ${label}`}  ${chalk.dim("compiler")} ${plan.compilerVersion}`,
      );
    const completion = await runAuthoringCompiler({
      client,
      root: snapshot.root,
      sessionId: prepared.sessionId,
      buildId,
      plan,
    });
    if (options.reporter)
      options.reporter.authoringAccepted(
        completion.itemCount,
        completion.digest,
      );
    else
      console.log(
        chalk.green(
          `✓ Canonical Runtime IR accepted (${completion.itemCount} records, ${completion.digest.slice(0, 20)}…)`,
        ),
      );
    return {
      sessionId: completion.sessionId,
      buildId: completion.buildId,
    };
  };

  try {
    let build = prepared.result.authoring
      ? await compileOne(prepared.result.authoring, prepared.buildId, null)
      : null;
    const sourceBuilds: SourceAuthoringBuild[] = [];
    for (const [source, plan] of sourcePlans) {
      const compiled = await compileOne(plan, `build-${randomUUID()}`, source);
      if (build === null) build = { ...compiled, source };
      else sourceBuilds.push({ source, build: compiled });
    }
    return { build, sourceBuilds };
  } catch (error) {
    await Promise.allSettled(
      attempted.map((build) =>
        client.discardAuthoring(build.sessionId, build.buildId),
      ),
    );
    throw error;
  }
}

export async function buildAuthoredRuntime(
  options: BuildAuthoringOptions,
): Promise<void> {
  const snapshot = await loadDryvWorkspace(options.root);
  const connected = await connectProjectSession(options.apiUrl, snapshot.root);

  try {
    const prepared = await prepareRuntimeForOperation(
      connected.client,
      snapshot,
      {
        yes: options.yes === true,
        input: options.input !== false,
        ...(options.reporter === undefined
          ? {}
          : { reporter: options.reporter }),
      },
    );

    if (prepared.build === null) {
      const message =
        "Dryv source is already canonical Runtime IR; no author compiler is required.";
      options.reporter?.success(message) ??
        console.log(chalk.green(`✓ ${message}`));
      return;
    }

    options.reporter?.note(
      `project ${connected.projectSessionId}  session ${prepared.build.sessionId}  build ${prepared.build.buildId}`,
    ) ??
      console.log(
        chalk.dim(
          `project ${connected.projectSessionId}  session ${prepared.build.sessionId}  build ${prepared.build.buildId}`,
        ),
      );
    for (const entry of prepared.sourceBuilds) {
      await connected.client.discardAuthoring(
        entry.build.sessionId,
        entry.build.buildId,
      );
    }
    await connected.client.discardAuthoring(
      prepared.build.sessionId,
      prepared.build.buildId,
    );
  } finally {
    connected.client.clearActivity();
    await connected.session.close();
  }
}
