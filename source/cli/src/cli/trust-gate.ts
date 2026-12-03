import {
  trustWorkspace,
  type WorkspaceTrustStatus,
  workspaceTrustStatus,
} from "#root/src/workspace/trust.js";
import type { InteractionPolicy } from "./interaction.ts";

export type WorkspaceTrustGateStatus = "trusted" | "required" | "declined";

export interface WorkspaceTrustGateResult {
  readonly status: WorkspaceTrustGateStatus;
  readonly trust: WorkspaceTrustStatus;
  readonly granted: boolean;
}

export type WorkspaceTrustPrompt = (
  status: WorkspaceTrustStatus,
) => Promise<boolean>;

export async function ensureWorkspaceTrust(
  root: string,
  policy: InteractionPolicy,
  prompt: WorkspaceTrustPrompt,
  env: NodeJS.ProcessEnv = process.env,
): Promise<WorkspaceTrustGateResult> {
  const current = await workspaceTrustStatus(root, env);
  if (current.trusted) {
    return Object.freeze({
      status: "trusted",
      trust: current,
      granted: false,
    });
  }

  if (!policy.canPrompt) {
    return Object.freeze({
      status: "required",
      trust: current,
      granted: false,
    });
  }

  const approved = await prompt(current);
  if (!approved) {
    return Object.freeze({
      status: "declined",
      trust: current,
      granted: false,
    });
  }

  const trusted = await trustWorkspace(root, env);
  return Object.freeze({
    status: "trusted",
    trust: trusted,
    granted: true,
  });
}
