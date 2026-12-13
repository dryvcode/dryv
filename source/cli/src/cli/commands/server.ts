import chalk from "chalk";
import type { DryvApiClient } from "#root/src/api/client.js";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { printDeveloperDiagnostics } from "#root/src/cli/output.js";
import { developerDiagnostics } from "#root/src/diagnostics/developer.js";
import { applyConfigChange } from "#root/src/workspace/configure.js";
import {
  defaultServerManifestPath,
  parseTemplateServerEndpoint,
  planServerSetup,
  type ServerDiagnostic,
  validateServerManifest,
} from "#root/src/workspace/server.js";
import { doctorTemplateServerRuntime } from "#root/src/workspace/template-server.js";
import { approveConfigChange, printConfigPreview } from "./init-configure.ts";
import {
  apiClient,
  optionsWithResolvedApi,
  type ServerDoctorCommandOptions,
  type ServerInfoCommandOptions,
  type ServerManifestCommandOptions,
  type ServerSetupCommandOptions,
} from "./shared.ts";
import { ensureTrustedForCommand } from "./trust.ts";

export async function runServerInfo(
  options: ServerInfoCommandOptions,
): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const info = await (await apiClient(options.api)).info();
  if (options.json) {
    printMachineResult("server.info", "ok", {
      api: {
        name: info.name,
        version: info.version,
        url: info.url,
        engineVersion: info.engine.engineVersion,
      },
      apiResolution: resolved.apiResolution,
      templateServers: info.templateServers,
    });
    return;
  }
  console.log(chalk.bold(`${info.name} ${info.version}`));
  console.log(`API:    ${info.url ?? options.api}`);
  console.log(
    `API source: ${resolved.apiResolution.source}${resolved.apiResolution.manifestPath === undefined ? "" : ` (${resolved.apiResolution.manifestPath})`}`,
  );
  console.log(`Engine: ${info.engine.engineVersion}`);
  console.log(
    chalk.bold(`\nTemplate Servers (${info.templateServers.length})`),
  );
  for (const server of info.templateServers) {
    const marker = server.ready ? chalk.green("●") : chalk.yellow("○");
    console.log(`  ${marker} ${server.name} ${chalk.dim(server.version)}`);
    console.log(chalk.dim(`      protocol ${server.protocolVersion}`));
    console.log(chalk.dim(`      HTTP     ${server.url ?? "none (stdio)"}`));
  }
}

export async function runServerPlugins(
  options: ServerInfoCommandOptions,
): Promise<void> {
  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const info = await (await apiClient(options.api)).info();
  const result = {
    apiResolution: resolved.apiResolution,
    templateServers: info.templateServers,
  };
  if (options.json) {
    printMachineResult("server.plugins", "ok", result);
    return;
  }
  console.log(chalk.bold(`Template Servers (${info.templateServers.length})`));
  if (info.templateServers.length === 0) {
    console.log(chalk.dim("  none connected"));
    return;
  }
  for (const server of info.templateServers) {
    const marker = server.ready ? chalk.green("●") : chalk.yellow("○");
    console.log(`  ${marker} ${server.name} ${chalk.dim(server.version)}`);
    console.log(chalk.dim(`      protocol ${server.protocolVersion}`));
    console.log(chalk.dim(`      HTTP     ${server.url ?? "none (stdio)"}`));
  }
}

export async function runServerInspect(
  options: ServerManifestCommandOptions,
): Promise<void> {
  const manifestPath = defaultServerManifestPath(options.root);
  const checked = await validateServerManifest(manifestPath);
  if (options.json) {
    printMachineResult(
      "server.inspect",
      checked.diagnostics.length === 0 ? "ok" : "issues",
      {
        ...checked,
        developerDiagnostics: developerDiagnostics(
          "server",
          "server.inspect",
          checked.diagnostics,
        ),
      },
    );
    return;
  }
  console.log(chalk.bold(`Dryv server manifest · ${manifestPath}`));
  if (checked.manifest !== null) {
    for (const server of checked.manifest.servers) {
      console.log(`  ${server.kind} ${server.name} ${chalk.dim(server.url)}`);
      if (server.command.length > 0)
        console.log(chalk.dim(`    command ${server.command.join(" ")}`));
    }
  }
  printDeveloperDiagnostics(
    developerDiagnostics("server", "server.inspect", checked.diagnostics),
  );
}

export async function runServerValidate(
  options: ServerManifestCommandOptions,
): Promise<void> {
  const manifestPath = defaultServerManifestPath(options.root);
  const checked = await validateServerManifest(manifestPath);
  const valid = !checked.diagnostics.some(
    (diagnostic) => diagnostic.severity === "error",
  );
  if (options.json) {
    printMachineResult(
      "server.validate",
      valid ? "valid" : "invalid",
      {
        ...checked,
        developerDiagnostics: developerDiagnostics(
          "server",
          "server.validate",
          checked.diagnostics,
        ),
      },
      valid
        ? null
        : (checked.diagnostics[0]?.code ?? CLI_DIAGNOSTIC.configurationInvalid),
    );
  } else if (valid) {
    console.log(chalk.green(`✓ Server manifest is valid.`));
    console.log(chalk.dim(`  ${manifestPath}`));
  } else {
    printDeveloperDiagnostics(
      developerDiagnostics("server", "server.validate", checked.diagnostics),
    );
  }
  if (!valid) process.exitCode = 1;
}

export async function runServerDoctor(
  options: ServerDoctorCommandOptions,
): Promise<void> {
  if (
    options.launch &&
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;

  const resolved = await optionsWithResolvedApi(options);
  options = resolved;
  const manifestPath = defaultServerManifestPath(options.root);
  const checked = await validateServerManifest(manifestPath);
  const issues: ServerDiagnostic[] = [...checked.diagnostics];

  let apiInfo: Awaited<ReturnType<DryvApiClient["info"]>> | null = null;
  try {
    apiInfo = await (await apiClient(options.api)).info();
  } catch (error: unknown) {
    issues.push({
      code: "server.api.unreachable",
      severity: "error",
      message: error instanceof Error ? error.message : String(error),
      path: manifestPath,
    });
  }

  const templateServers =
    checked.manifest?.servers.filter(
      (server) => server.kind === "TEMPLATE_SERVER",
    ) ?? [];
  const templateResults: Awaited<
    ReturnType<typeof doctorTemplateServerRuntime>
  >[] = [];
  for (const server of templateServers) {
    const runtime = await doctorTemplateServerRuntime(
      options.root,
      server,
      manifestPath,
      options.launch,
    );
    templateResults.push(runtime);
    issues.push(...runtime.result.diagnostics);
  }

  const ready = !issues.some((issue) => issue.severity === "error");
  const payload = {
    manifestPath,
    api: options.api,
    apiResolution: resolved.apiResolution,
    manifest: checked.manifest,
    apiInfo,
    templateServers: templateResults,
    issues,
    developerDiagnostics: developerDiagnostics(
      "server",
      "server.doctor",
      issues,
    ),
  };
  if (options.json) {
    printMachineResult("server.doctor", ready ? "ready" : "issues", payload);
  } else {
    console.log(
      chalk.dim(`API ${options.api} (${resolved.apiResolution.source})`),
    );
    if (ready) {
      console.log(chalk.green("✓ Server runtime is ready."));
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("server", "server.doctor", issues),
      );
    }
  }
  if (!ready) process.exitCode = 1;
}

export async function runServerSetup(
  options: ServerSetupCommandOptions,
): Promise<void> {
  if (
    !(await ensureTrustedForCommand(options.root, {
      json: options.json,
      input: options.input,
    }))
  )
    return;
  const templates = options.template.map(parseTemplateServerEndpoint);
  const change = await planServerSetup({
    root: options.root,
    output: options.output,
    apiName: options.name,
    apiUrl: options.url,
    templates,
  });

  if (options.dryRun) {
    if (options.json) {
      printMachineResult("server.setup", "preview", {
        path: change.path,
        content: change.content,
      });
    } else {
      printConfigPreview(
        "Dryv server setup preview",
        change.path,
        change.content,
      );
    }
    return;
  }

  if (!options.json)
    printConfigPreview(
      "Dryv server setup will write",
      change.path,
      change.content,
    );
  if (!(await approveConfigChange("Update servers in dryv.yaml?", options))) {
    if (options.json) {
      printMachineResult(
        "server.setup",
        "input-required",
        {
          path: change.path,
          message: "use --yes to write the manifest non-interactively",
        },
        CLI_DIAGNOSTIC.inputRequired,
      );
    } else {
      console.error(
        chalk.yellow(
          "DRYV_INPUT_REQUIRED: use --yes to write the manifest non-interactively",
        ),
      );
    }
    process.exitCode = process.exitCode === 130 ? 130 : 2;
    return;
  }

  await applyConfigChange(change, true);
  if (options.json) {
    printMachineResult("server.setup", "applied", { path: change.path });
  } else {
    console.log(chalk.green(`✓ Wrote ${change.path}`));
    console.log(
      chalk.dim(
        "Self-hosted container/Compose deployment remains a release/deployment concern; this command only writes explicit Dryv server wiring.",
      ),
    );
  }
}
