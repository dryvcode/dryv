import chalk from "chalk";
import { printMachineResult } from "#root/src/cli/machine.js";
import {
  apiClient,
  type InfoCommandOptions,
  optionsWithResolvedApi,
} from "./shared.ts";

export async function runInfo(options: InfoCommandOptions): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const info = await (await apiClient(options.api)).info();
  if (options.json === true) {
    printMachineResult("info", "ok", {
      info,
      apiResolution: resolved.apiResolution,
    });
    return;
  }
  console.log(chalk.bold(`${info.name} ${info.version}`));
  console.log(`API:    ${info.url ?? options.api}`);
  console.log(
    `API source: ${resolved.apiResolution.source}${resolved.apiResolution.manifestPath === undefined ? "" : ` (${resolved.apiResolution.manifestPath})`}`,
  );
  console.log(`Engine: ${info.engine.engineVersion}`);
  console.log(`Workflows: ${info.engine.workflows.join(", ") || "none"}`);
  console.log(
    `Authoring protocol: ${info.engine.authoringProtocolVersions.join(", ") || "none"}`,
  );
  console.log(
    `Runtime IR: ${info.engine.runtimeIRVersions.join(", ") || "none"}`,
  );

  if (info.clientSession !== null) {
    console.log(chalk.bold("\nClient sessions"));
    console.log(`  WebSocket: ${info.clientSession.websocketUrl}`);
    console.log(
      `  Heartbeat: every ${info.clientSession.heartbeatIntervalSeconds}s · timeout ${info.clientSession.heartbeatTimeoutSeconds}s`,
    );
    console.log(`  Streams:   ${info.clientSession.streams.join(", ")}`);
  }

  console.log(
    chalk.bold(`\nTemplate servers (${info.templateServers.length})`),
  );
  if (info.templateServers.length === 0) {
    console.log(chalk.dim("  none connected"));
  } else {
    for (const server of info.templateServers) {
      const state = server.ready ? chalk.green("●") : chalk.yellow("○");
      console.log(
        `  ${state} ${chalk.bold(server.name)} ${chalk.dim(server.version)}`,
      );
      console.log(chalk.dim(`      HTTP     ${server.url ?? "none (stdio)"}`));
      console.log(
        chalk.dim(`      WS   ${server.websocketUrl ?? "none (stdio)"}`),
      );
    }
  }
}
