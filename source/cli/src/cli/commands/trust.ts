import chalk from "chalk";
import {
  confirmPrompt,
  defaultInteractionPolicy,
  PromptCancelled,
} from "#root/src/cli/interaction.js";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { ensureWorkspaceTrust } from "#root/src/cli/trust-gate.js";
import { inheritCheckpoints } from "#root/src/workspace/checkpoints.js";
import {
  inheritWorkspaceTrust,
  revokeWorkspaceTrust,
  trustRequiredResult,
  trustWorkspace,
  type WorkspaceTrustStatus,
  workspaceTrustStatus,
} from "#root/src/workspace/trust.js";
import type { TrustCommandOptions } from "./shared.ts";

export function printTrustRequired(
  status: WorkspaceTrustStatus,
  json: boolean,
): void {
  if (json) {
    printMachineResult(
      "trust",
      "trust-required",
      trustRequiredResult(status),
      CLI_DIAGNOSTIC.trustRequired,
    );
  } else {
    console.error(chalk.red("DRYV_TRUST_REQUIRED"));
    console.error(`  Workspace: ${status.canonicalPath}`);
    console.error(
      "  This workspace is not trusted for project-controlled Dryv execution.",
    );
    console.error(
      "  Interactive commands prompt automatically; automation can run dryv trust --yes first.",
    );
  }
  process.exitCode = 2;
}

export async function ensureTrustedForCommand(
  root: string,
  options: { readonly json?: boolean; readonly input?: boolean } = {},
): Promise<boolean> {
  const policy = defaultInteractionPolicy({
    input: options.input ?? true,
    yes: false,
    json: options.json === true,
    quiet: false,
  });

  try {
    const result = await ensureWorkspaceTrust(root, policy, async (status) => {
      console.log(
        chalk.bold(
          "Dryv needs permission to execute project-controlled operations.",
        ),
      );
      console.log(`\nWorkspace\n  ${status.canonicalPath}`);
      console.log("\nThis may include");
      console.log("  author/compiler execution");
      console.log("  dependency installation");
      console.log("  generated-file actions");
      console.log("  final commands");
      console.log(
        chalk.dim(
          "\nTrust is stored locally on this machine and is not written into the project.",
        ),
      );
      return await confirmPrompt("Trust this workspace and continue?", policy);
    });

    if (result.status === "trusted") {
      if (result.granted) {
        console.log(
          chalk.green(`✓ Trusted workspace: ${result.trust.canonicalPath}`),
        );
      }
      return true;
    }

    if (result.status === "declined") {
      console.error(chalk.yellow("Workspace remains untrusted."));
      process.exitCode = 2;
      return false;
    }

    printTrustRequired(result.trust, options.json === true);
    return false;
  } catch (error: unknown) {
    if (error instanceof PromptCancelled) {
      console.log(chalk.dim("Workspace trust cancelled."));
      process.exitCode = 130;
      return false;
    }
    throw error;
  }
}

async function runTrustInherit(
  from: string,
  options: TrustCommandOptions,
): Promise<void> {
  const status = await inheritWorkspaceTrust(from, options.root);
  await inheritCheckpoints(from, status.canonicalPath);
  if (options.json) {
    printMachineResult("trust.grant", "trusted", {
      workspace: status.canonicalPath,
      inheritedFrom: status.record?.inheritedFrom ?? null,
    });
    return;
  }
  console.log(chalk.green(`✓ Trusted workspace: ${status.canonicalPath}`));
}

export async function runTrustGrant(
  options: TrustCommandOptions,
): Promise<void> {
  if (options.from !== undefined)
    return await runTrustInherit(options.from, options);
  const before = await workspaceTrustStatus(options.root);
  if (before.trusted) {
    if (options.json)
      printMachineResult("trust.grant", "trusted", {
        workspace: before.canonicalPath,
      });
    else
      console.log(
        chalk.green(`✓ Workspace already trusted: ${before.canonicalPath}`),
      );
    return;
  }
  const policy = defaultInteractionPolicy(options);
  let approved = options.yes;
  if (!approved && policy.canPrompt) {
    try {
      console.log(
        chalk.bold(
          "This workspace may execute project-controlled Dryv operations.",
        ),
      );
      console.log(`\nWorkspace\n  ${before.canonicalPath}`);
      console.log(
        "\nPotential execution\n  author/compiler\n  dependency installation\n  generated-file actions\n  final commands",
      );
      approved = await confirmPrompt("Trust this workspace?", policy);
    } catch (error: unknown) {
      if (!(error instanceof PromptCancelled)) throw error;
      process.exitCode = 130;
      return;
    }
  }
  if (!approved) {
    if (options.json)
      printMachineResult(
        "trust.grant",
        "trust-required",
        trustRequiredResult(before),
        CLI_DIAGNOSTIC.trustRequired,
      );
    else
      console.error(
        "DRYV_TRUST_REQUIRED: use dryv trust --yes to grant trust non-interactively",
      );
    process.exitCode = 2;
    return;
  }
  const status = await trustWorkspace(options.root);
  if (options.json) {
    printMachineResult("trust.grant", "trusted", {
      workspace: status.canonicalPath,
    });
    return;
  }
  console.log(chalk.green(`✓ Trusted workspace: ${status.canonicalPath}`));
}

export async function runTrustStatus(
  options: TrustCommandOptions,
): Promise<void> {
  const status = await workspaceTrustStatus(options.root);
  if (options.json) {
    printMachineResult(
      "trust.status",
      status.trusted ? "trusted" : "untrusted",
      {
        workspace: status.canonicalPath,
        trustedAt: status.record?.trustedAt ?? null,
      },
    );
    return;
  }
  console.log(
    status.trusted
      ? chalk.green(`✓ Trusted workspace: ${status.canonicalPath}`)
      : chalk.yellow(`Untrusted workspace: ${status.canonicalPath}`),
  );
}

export async function runTrustRevoke(
  options: TrustCommandOptions,
): Promise<void> {
  const status = await revokeWorkspaceTrust(options.root);
  if (options.json) {
    printMachineResult("trust.revoke", "untrusted", {
      workspace: status.canonicalPath,
    });
    return;
  }
  console.log(
    chalk.green(`✓ Revoked workspace trust: ${status.canonicalPath}`),
  );
}
