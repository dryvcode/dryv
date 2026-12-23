#!/usr/bin/env bun
import {
  cpSync,
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join, relative, resolve, sep } from "node:path";
import { cliCommand, skipWithoutCli } from "#repo/source/sdk/checks/cli.ts";

const ROOT = resolve(import.meta.dir, "../../../..");
const PACKS = join(ROOT, "source/engine/python/engine/tests/fixtures/packs");
const FIXTURE = join(ROOT, "source/sdk/tests/fixtures/projects/core-journey");
const API = process.env.DRYV_API_URL ?? "http://127.0.0.1:8750";

type ChangeExplanation = {
  analysisAvailable: boolean;
  causes: Array<{
    id: string;
    kind: string;
    subject: string;
    affectedArtifacts: string[];
  }>;
  effects: Array<{ kind: string; currentPath: string; causes: string[] }>;
  counts: { artifactsChanged: number };
};

type ExplainCommandResult = {
  status: string;
  result: { explanation: ChangeExplanation };
};

// Match the author and both local compiler providers to the current checkout.
const env = {
  ...process.env,
  PATH: [
    join(ROOT, "source/plugins/authoring/typescript/compiler/bin"),
    join(ROOT, "source/plugins/authoring/python/compiler/.venv/bin"),
    process.env.PATH,
  ].join(delimiter),
};

function run(command: string[], cwd: string, capture = false): string {
  const result = Bun.spawnSync(command, {
    cwd,
    env,
    stdout: capture ? "pipe" : "inherit",
    stderr: capture ? "pipe" : "inherit",
  });
  if (result.exitCode !== 0) {
    const output = capture
      ? `\n${result.stdout?.toString() ?? ""}${result.stderr?.toString() ?? ""}`
      : "";
    throw new Error(
      `${command.join(" ")} failed (${result.exitCode})${output}`,
    );
  }
  return capture ? (result.stdout?.toString() ?? "") : "";
}

function runResult(
  command: string[],
  cwd: string,
): { exitCode: number; stdout: string; stderr: string } {
  const result = Bun.spawnSync(command, {
    cwd,
    env,
    stdout: "pipe",
    stderr: "pipe",
  });
  return {
    exitCode: result.exitCode,
    stdout: result.stdout.toString(),
    stderr: result.stderr.toString(),
  };
}

type MachineCommandResult = {
  status: string;
  code: string | null;
};

function machineResult(output: string): MachineCommandResult {
  const version = output.indexOf('"version": "dryv.cli.result/v1alpha1"');
  const start = version < 0 ? -1 : output.lastIndexOf("{", version);
  if (start < 0)
    throw new Error(`CLI output omitted the machine result\n${output}`);
  return JSON.parse(output.slice(start)) as MachineCommandResult;
}

async function reachable(): Promise<boolean> {
  try {
    return (await fetch(`${API}/`)).ok;
  } catch {
    return false;
  }
}

async function main(): Promise<void> {
  skipWithoutCli("core journey");
  if (!(await reachable())) {
    throw new Error(`Dryv API is unavailable at ${API}.`);
  }
  const project = mkdtempSync(join(tmpdir(), "dryv-core-journey-"));
  try {
    cpSync(FIXTURE, project, { recursive: true });
    const packagePath = join(project, "package.json");
    const manifest = JSON.parse(readFileSync(packagePath, "utf8")) as {
      dependencies: Record<string, string>;
      overrides?: Record<string, string>;
    };
    manifest.overrides = {
      ...manifest.overrides,
      "@dryvcode/author": `file:${join(ROOT, "source/plugins/authoring/typescript/author")}`,
    };
    writeFileSync(packagePath, `${JSON.stringify(manifest, null, 2)}\n`);
    for (const name of [
      "class-validator",
      "typeorm",
      "nestjs",
      "nextjs-app-router",
    ]) {
      if (existsSync(join(PACKS, name, "dryv.pack.yaml")))
        cpSync(join(PACKS, name), join(project, "packs", name), {
          recursive: true,
          filter: (path) =>
            !relative(join(PACKS, name), path).split(sep).includes("tests"),
        });
    }
    run(["git", "init", "-q"], project);
    run(["git", "add", "-A"], project);
    run([...cliCommand(), "trust", "--root", project, "--yes"], ROOT);
    run(
      [...cliCommand(), "build", "--root", project, "--yes", "--api", API],
      ROOT,
    );
    run(
      [
        ...cliCommand(),
        "ir",
        "build",
        "--root",
        project,
        "--yes",
        "--api",
        API,
        "--format",
        "json",
        "--out",
        ".dryv/ir-command",
      ],
      ROOT,
    );
    if (
      !readFileSync(
        join(project, ".dryv/ir-command/dryv.ir.json"),
        "utf8",
      ).includes('"version": "dryv.ir/v1alpha1"')
    ) {
      throw new Error("dryv ir build did not write Runtime IR output");
    }
    run(
      [...cliCommand(), "generate", "--root", project, "--yes", "--api", API],
      ROOT,
    );
    const initialLayout = readFileSync(
      join(project, "out/web/app/layout.tsx"),
      "utf8",
    );
    if (
      !initialLayout.includes("@media (prefers-color-scheme: dark)") ||
      !initialLayout.includes('--surface-background: "#18231d"')
    ) {
      throw new Error(
        "generated Next.js theme omitted its declared dark mode role override",
      );
    }
    run(["bun", "install", "--silent"], project);
    run(["bun", "test", "tests/runtime-integration.test.ts"], project);

    const scaffold = join(project, "out", "web", "app", "custom.css");
    const layout = join(project, "out", "web", "app", "layout.tsx");
    writeFileSync(scaffold, "/* developer edit preserved */\n");
    const authorPath = join(project, "contracts", "index.ts");
    const originalAuthor = readFileSync(authorPath, "utf8");
    const changedAuthor = originalAuthor
      .replace("#18231d", "#112233")
      .replace(
        "DisplayName: property.string(),",
        "DisplayName: property.string().length({ min: 2 }),",
      );
    if (changedAuthor === originalAuthor)
      throw new Error("Core author changes were not applied");
    writeFileSync(authorPath, changedAuthor);
    run(
      [...cliCommand(), "build", "--root", project, "--yes", "--api", API],
      ROOT,
    );
    const explain = run(
      [
        ...cliCommand(),
        "--root",
        project,
        "--api",
        API,
        "--json",
        "explain",
        "change",
      ],
      ROOT,
      true,
    );
    const explainStart = explain.indexOf(
      '{\n  "version": "dryv.cli.result/v1alpha1"',
    );
    if (explainStart < 0)
      throw new Error(
        `explain output did not contain its machine result\n${explain}`,
      );
    const explanation = (
      JSON.parse(explain.slice(explainStart)) as ExplainCommandResult
    ).result.explanation;
    const changedEffects = explanation.effects.filter(
      (effect) => effect.kind === "artifact-changed",
    );
    const changedDto = changedEffects.find((effect) =>
      effect.currentPath.endsWith("create-user-request.dto.ts"),
    );
    if (
      !explanation.analysisAvailable ||
      explanation.counts.artifactsChanged === 0 ||
      !changedDto ||
      changedDto.causes.length === 0
    ) {
      throw new Error(
        `explain output omitted the changed DTO or its causes\n${explain}`,
      );
    }
    if (
      !explanation.causes.some(
        (cause) =>
          cause.subject === "main:#/properties/primitives/core.DisplayName",
      )
    ) {
      throw new Error(
        `explain output omitted the changed display-name property cause\n${JSON.stringify(explanation.causes)}`,
      );
    }

    const irPath = join(project, ".dryv", "ir", "dryv.ir.json");
    const lastGoodIr = readFileSync(irPath, "utf8");
    writeFileSync(authorPath, "export default { invalid TypeScript\n");
    const failedBuild = Bun.spawnSync(
      [...cliCommand(), "build", "--root", project, "--yes", "--api", API],
      {
        cwd: ROOT,
        stdout: "pipe",
        stderr: "pipe",
      },
    );
    if (failedBuild.exitCode === 0)
      throw new Error("invalid author source unexpectedly built");
    if (readFileSync(irPath, "utf8") !== lastGoodIr)
      throw new Error("failed author build replaced the last good Runtime IR");
    writeFileSync(authorPath, changedAuthor);
    run(
      [...cliCommand(), "build", "--root", project, "--yes", "--api", API],
      ROOT,
    );
    const second = run(
      [...cliCommand(), "generate", "--root", project, "--yes", "--api", API],
      ROOT,
      true,
    );

    if (readFileSync(scaffold, "utf8") !== "/* developer edit preserved */\n")
      throw new Error("scaffold edit was overwritten");
    if (!readFileSync(layout, "utf8").includes("#112233"))
      throw new Error("managed theme output did not change");
    if (
      !readFileSync(layout, "utf8").includes('--surface-background: "#112233"')
    ) {
      throw new Error(
        "dark mode role override did not follow the changed theme token",
      );
    }
    if (
      !readFileSync(
        join(project, "out/backend/dtos/src/core/create-user-request.dto.ts"),
        "utf8",
      ).includes("@MinLength(2)")
    ) {
      throw new Error(
        "managed DTO output did not reflect the updated field rule",
      );
    }
    if (!second.includes("project-owned scaffold"))
      throw new Error("regeneration report omitted scaffold preservation");
    const status = run(
      [...cliCommand(), "status", "--root", project, "--api", API, "--json"],
      ROOT,
      true,
    );
    if (
      !status.includes("scaffold") ||
      changedEffects.some((effect) => effect.causes.length === 0)
    ) {
      throw new Error(
        `status/explain evidence is incomplete\nSTATUS ${status}\nEXPLAIN ${explain}`,
      );
    }

    const changedThemeAuthor = readFileSync(authorPath, "utf8").replace(
      "#112233",
      "#224466",
    );
    writeFileSync(layout, "/* developer edit to managed file */\n");
    writeFileSync(authorPath, changedThemeAuthor);
    run(
      [...cliCommand(), "build", "--root", project, "--yes", "--api", API],
      ROOT,
    );
    const plan = run(
      [...cliCommand(), "plan", "--root", project, "--api", API],
      ROOT,
      true,
    );
    if (
      !plan.includes("Manual edits conflict with changed definitions") ||
      !plan.includes("out/web/app/layout.tsx")
    ) {
      throw new Error(
        `plan output omitted the managed theme conflict\n${plan}`,
      );
    }
    const why = run(
      [
        ...cliCommand(),
        "why",
        "--verbose",
        "out/web/app/layout.tsx",
        "--root",
        project,
        "--api",
        API,
      ],
      ROOT,
      true,
    );
    if (
      !why.includes("manual-drift-and-generation-change") ||
      !why.includes("Apply is blocked")
    ) {
      throw new Error(
        `why output did not identify the managed conflict\n${why}`,
      );
    }

    const blocked = runResult(
      [
        ...cliCommand(),
        "generate",
        "--root",
        project,
        "--yes",
        "--api",
        API,
        "--json",
      ],
      ROOT,
    );
    const blockedResult = machineResult(blocked.stdout);
    if (
      blocked.exitCode !== 4 ||
      blockedResult.status !== "conflict" ||
      blockedResult.code !== "DRYV_MANAGED_CONFLICT"
    ) {
      throw new Error(
        `default generation did not block on the conflict\n${blocked.stdout}\n${blocked.stderr}`,
      );
    }
    if (
      readFileSync(layout, "utf8") !== "/* developer edit to managed file */\n"
    ) {
      throw new Error("default conflict handling overwrote the managed file");
    }

    const kept = machineResult(
      run(
        [
          ...cliCommand(),
          "generate",
          "--root",
          project,
          "--yes",
          "--api",
          API,
          "--json",
          "--conflicts",
          "keep",
        ],
        ROOT,
        true,
      ),
    );
    if (
      kept.status !== "kept-conflicts" ||
      readFileSync(layout, "utf8") !== "/* developer edit to managed file */\n"
    ) {
      throw new Error(
        `keep did not preserve the manual edit\n${JSON.stringify(kept)}`,
      );
    }

    const overwritten = machineResult(
      run(
        [
          ...cliCommand(),
          "generate",
          "--root",
          project,
          "--yes",
          "--api",
          API,
          "--json",
          "--conflicts",
          "overwrite",
        ],
        ROOT,
        true,
      ),
    );
    if (
      overwritten.status !== "applied" ||
      !readFileSync(layout, "utf8").includes("#224466")
    ) {
      throw new Error(
        `overwrite did not apply the definition output\n${JSON.stringify(overwritten)}`,
      );
    }
    console.log("✓ synchronized Core journey passed");
  } finally {
    rmSync(project, { recursive: true, force: true });
  }
}

await main();
