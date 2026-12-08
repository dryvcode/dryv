import { stat } from "node:fs/promises";
import path from "node:path";
import chalk from "chalk";
import { CLI_DIAGNOSTIC, printMachineResult } from "#root/src/cli/machine.js";
import { printDeveloperDiagnostics } from "#root/src/cli/output.js";
import { validateLocalPack } from "#root/src/developer/packs.js";
import { developerDiagnostics } from "#root/src/diagnostics/developer.js";
import { validateServerManifest } from "#root/src/workspace/server.js";
import { runValidate } from "./plan-apply.ts";
import { runServerValidate } from "./server.ts";
import { apiClient, type CheckCommandOptions } from "./shared.ts";

export async function fileExists(target: string): Promise<boolean> {
  try {
    const info = await stat(target);
    return info.isFile();
  } catch {
    return false;
  }
}

export const CHECK_ARTIFACT_FILES = Object.freeze([
  { artifact: "project" as const, file: "dryv.yaml" },
  { artifact: "pack" as const, file: "dryv.pack.yaml" },
  { artifact: "server" as const, file: "dryv.server.yaml" },
]);

export async function detectCheckArtifacts(
  root: string,
  explicit: CheckCommandOptions["artifact"],
): Promise<readonly NonNullable<CheckCommandOptions["artifact"]>[]> {
  if (explicit !== undefined) return [explicit];
  const found: NonNullable<CheckCommandOptions["artifact"]>[] = [];
  for (const candidate of CHECK_ARTIFACT_FILES) {
    if (
      candidate.artifact === "server" &&
      (await fileExists(path.join(root, "dryv.yaml")))
    )
      continue;
    if (await fileExists(path.join(root, candidate.file)))
      found.push(candidate.artifact);
  }
  return Object.freeze(found);
}

export async function resolveCheckTarget(
  target: string | undefined,
  fallbackRoot: string,
  explicit: CheckCommandOptions["artifact"],
): Promise<{
  readonly root: string;
  readonly found: readonly NonNullable<CheckCommandOptions["artifact"]>[];
  readonly mismatch: string | null;
}> {
  const resolved = path.resolve(target ?? fallbackRoot);
  try {
    const info = await stat(resolved);
    if (info.isFile()) {
      const matched = CHECK_ARTIFACT_FILES.find(
        (candidate) => candidate.file === path.basename(resolved),
      );
      if (matched === undefined) {
        return { root: path.dirname(resolved), found: [], mismatch: null };
      }
      if (explicit !== undefined && explicit !== matched.artifact) {
        return {
          root: path.dirname(resolved),
          found: [matched.artifact],
          mismatch: `explicit artifact ${explicit} does not match ${matched.file} (${matched.artifact})`,
        };
      }
      return {
        root: path.dirname(resolved),
        found: [matched.artifact],
        mismatch: null,
      };
    }
  } catch {
    // Missing targets are diagnosed below through normal artifact detection.
  }
  return {
    root: resolved,
    found: await detectCheckArtifacts(resolved, explicit),
    mismatch: null,
  };
}

export async function runCheck(
  target: string | undefined,
  options: CheckCommandOptions,
): Promise<void> {
  const detected = await resolveCheckTarget(
    target,
    options.root,
    options.artifact,
  );
  const root = detected.root;
  const found = detected.found;

  if (detected.mismatch !== null) {
    const diagnostic = {
      code: "check.artifact.filename_mismatch",
      message: detected.mismatch,
      path: root,
    };
    if (options.json) {
      printMachineResult(
        "check",
        "invalid",
        {
          root,
          candidates: found,
          developerDiagnostics: developerDiagnostics(
            found[0] ?? "project",
            found[0] === "pack"
              ? "pack.validate"
              : found[0] === "server"
                ? "server.validate"
                : "project.validate",
            [diagnostic],
          ),
        },
        CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics(
          found[0] ?? "project",
          found[0] === "pack"
            ? "pack.validate"
            : found[0] === "server"
              ? "server.validate"
              : "project.validate",
          [diagnostic],
        ),
      );
    }
    process.exitCode = 1;
    return;
  }

  if (found.length === 0) {
    const diagnostic = {
      code: "check.artifact.missing",
      message: "no Dryv artifact file found",
      path: root,
    };
    if (options.json) {
      printMachineResult(
        "check",
        "invalid",
        {
          root,
          candidates: found,
          developerDiagnostics: developerDiagnostics(
            "project",
            "project.validate",
            [diagnostic],
          ),
        },
        CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("project", "project.validate", [diagnostic]),
      );
    }
    process.exitCode = 1;
    return;
  }

  if (found.length > 1) {
    const message = `multiple Dryv artifacts found (${found.join(", ")}); pass --artifact`;
    const diagnostic = {
      code: "check.artifact.ambiguous",
      message,
      path: root,
    };
    if (options.json) {
      printMachineResult(
        "check",
        "invalid",
        {
          root,
          candidates: found,
          developerDiagnostics: developerDiagnostics(
            "project",
            "project.validate",
            [diagnostic],
          ),
        },
        CLI_DIAGNOSTIC.configurationInvalid,
      );
    } else {
      printDeveloperDiagnostics(
        developerDiagnostics("project", "project.validate", [diagnostic]),
      );
    }
    process.exitCode = 1;
    return;
  }

  const artifact = found.at(0);
  if (!artifact)
    throw new TypeError("resolved check target has no artifact kind");
  if (artifact === "project") {
    await runValidate({ ...options, root }, "check");
    return;
  }

  if (artifact === "pack") {
    const result = await validateLocalPack(await apiClient(options.api), root);
    const normalized = developerDiagnostics(
      "pack",
      "pack.validate",
      result.result.diagnostics,
    );
    if (options.json) {
      printMachineResult(
        "check",
        result.result.valid ? "valid" : "invalid",
        { artifact, result, developerDiagnostics: normalized },
        result.result.valid
          ? null
          : (result.result.diagnostics[0]?.code ??
              CLI_DIAGNOSTIC.configurationInvalid),
      );
    } else if (result.result.valid) {
      console.log(chalk.green("✓ Pack valid."));
    } else {
      printDeveloperDiagnostics(normalized);
    }
    if (!result.result.valid) process.exitCode = 1;
    return;
  }

  const checked = await validateServerManifest(
    path.join(root, "dryv.server.yaml"),
  );
  const valid = !checked.diagnostics.some(
    (diagnostic) => diagnostic.severity === "error",
  );
  if (options.json) {
    printMachineResult(
      "check",
      valid ? "valid" : "invalid",
      {
        artifact,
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
  } else {
    await runServerValidate({ root, json: false });
  }
  if (!valid) process.exitCode = 1;
}
