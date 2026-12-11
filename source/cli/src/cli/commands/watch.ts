import chalk from "chalk";
import {
  activitySummary,
  connectProjectSession,
} from "#root/src/api/project-session.js";
import type { DryvClientSession } from "#root/src/api/session.js";
import {
  type ActivityEvent,
  ActivityStreamRef,
} from "#root/src/contracts/session.js";
import { loadDryvWorkspace } from "#root/src/workspace/loader.js";
import type { WatchCommandOptions } from "./shared.ts";

export function activityMarker(event: ActivityEvent): string {
  if (event.kind.endsWith(".failed")) return chalk.red("✖");
  if (event.kind.endsWith(".completed")) return chalk.green("✓");
  if (event.kind.endsWith(".started")) return chalk.cyan("→");
  if (event.kind.endsWith(".disconnected")) return chalk.yellow("○");
  if (event.kind.endsWith(".connected")) return chalk.green("●");
  if (event.kind === "generation.diagnostic") return chalk.yellow("!");
  return chalk.dim("·");
}

export function printActivity(event: ActivityEvent): void {
  const stream =
    event.stream.kind === "system"
      ? "system"
      : `${event.stream.kind}:${event.stream.id ?? "?"}`;
  console.log(
    `${chalk.dim(String(event.sequence).padStart(4))} ${activityMarker(event)} ${activitySummary(event)} ${chalk.dim(`[${stream}]`)}`,
  );
}

export async function waitForWatchStop(
  session: DryvClientSession,
): Promise<void> {
  let resolveSignal: (() => void) | null = null;
  const signal = new Promise<void>((resolve) => {
    resolveSignal = resolve;
  });
  const stop = (): void => resolveSignal?.();
  process.once("SIGINT", stop);
  process.once("SIGTERM", stop);
  try {
    await Promise.race([signal, session.waitUntilClosed()]);
  } finally {
    process.off("SIGINT", stop);
    process.off("SIGTERM", stop);
  }
}

export async function runWatch(options: WatchCommandOptions): Promise<void> {
  const snapshot = await loadDryvWorkspace(options.root);
  const connected = await connectProjectSession(options.api, snapshot.root, {
    afterSequence: options.fromNow ? null : 0,
    onActivity: printActivity,
  });

  try {
    console.log(chalk.bold("Watching Dryv project activity"));
    console.log(`  project ${chalk.cyan(connected.projectSessionId)}`);
    console.log(`  client  ${chalk.dim(connected.session.sessionId)}`);
    if (options.system) {
      await connected.session.subscribe(
        new ActivityStreamRef("system"),
        options.fromNow ? null : 0,
      );
      console.log(chalk.dim("  + system / Template Server activity"));
    }
    console.log(chalk.dim("Press Ctrl+C to stop.\n"));
    await waitForWatchStop(connected.session);
  } finally {
    connected.client.clearActivity();
    await connected.session.close();
  }
}
