import { describe, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";
import {
  childColorEnvironment,
  configuredEnginePort,
  hasExpectedRenderers,
} from "#repo/source/sdk/commands/dev.ts";
import {
  aggregateFailures,
  docsValidationSteps,
  hasAllRendererConnections,
  runBounded,
  runFullChecks,
  selectedExampleProjects,
  selectedSourceBunProjects,
  selectedSourcePythonProjects,
  testStages,
} from "#repo/source/sdk/commands/orchestrate.ts";
import { resolveSourceCommand } from "#repo/source/sdk/commands/source.ts";
import { TESTS_ROOT } from "#repo/source/sdk/tests/support/paths.ts";

const root = resolve(TESTS_ROOT, "../../..");

test("CLI quickstart and both pack suites exclusively share one Engine port", () => {
  const [[, parallel], [, serial, concurrency]] = testStages();
  const cli = join(root, "source/cli");
  expect(concurrency).toBe(1);
  expect(serial.filter((step) => step.cwd === cli)).toHaveLength(1);
  expect(serial.map((step) => step.name)).toContain("Rust RPC packs");
  expect(serial.map((step) => step.name)).toContain("SQLite pack");
  expect(parallel.some((step) => step.cwd === cli)).toBe(false);
  const jinja = join(root, "source/plugins/templating/jinja");
  expect(serial.at(-1)?.cwd).toBe(jinja);
  expect(parallel.some((step) => step.cwd === jinja)).toBe(false);
  expect(parallel.length).toBeGreaterThan(0);
});

describe("command entry points", () => {
  test("resolves the starter CLI and explicit runner overrides", () => {
    expect(cliCommand({})).toEqual([
      "bun",
      join(root, "source/cli/bin/dryv.ts"),
    ]);
    expect(cliCommand({ DRYV_CLI: " ./custom-client.ts " })).toEqual([
      "bun",
      resolve("custom-client.ts"),
    ]);
    expect(cliCommand({ DRYV_CLI: "./custom-client" })).toEqual([
      resolve("custom-client"),
    ]);
  });

  test("forwards component arguments and uses the repository root", () => {
    expect(
      resolveSourceCommand(["engine", "test", "--", "-k", "validation"]),
    ).toEqual({
      cwd: join(root, "source/engine/python/engine"),
      args: ["uv", "run", "--project", ".", "pytest", "-q", "-k", "validation"],
    });
    expect(resolveSourceCommand(["author", "python", "typecheck"])).toEqual({
      cwd: root,
      args: [
        "bun",
        "source/sdk/checks/python-types.ts",
        "--project",
        "source/plugins/authoring/python/author",
      ],
    });
    expect(docsValidationSteps()).toEqual([
      {
        name: "Docs links and paths",
        cwd: root,
        args: ["bun", "source/sdk/checks/docs.ts"],
      },
    ]);
  });

  test("shell launchers preserve arguments, exit status and working directory", () => {
    const directory = mkdtempSync(join(tmpdir(), "dryv-launchers-"));
    try {
      writeFileSync(
        join(directory, "bun"),
        `#!/bin/sh
if [ "$1" = source/sdk/commands/launch.mjs ]; then
  exec "${process.execPath}" "$@"
fi
if [ "$1" = --version ]; then
  echo 1.4.2
  exit 0
fi
pwd
printf '%s\\n' "$@"
exit 23
`,
        { mode: 0o755 },
      );
      for (const [launcher, command] of [
        ["dev", "dev"],
        ["check", "orchestrate"],
        ["source", "source"],
        ["release", "release"],
      ]) {
        const result = Bun.spawnSync(
          [
            "sh",
            join(root, "scripts", `${launcher}.sh`),
            "one argument",
            "--flag",
          ],
          {
            cwd: directory,
            env: {
              ...process.env,
              DRYV_RUNTIME: "bun",
              PATH: `${directory}:${process.env.PATH}`,
            },
          },
        );
        expect(result.exitCode).toBe(23);
        expect(result.stdout.toString().trim().split("\n")).toEqual([
          root,
          join(root, `source/sdk/commands/${command}.ts`),
          "one argument",
          "--flag",
        ]);
      }
    } finally {
      rmSync(directory, { recursive: true, force: true });
    }
  });
});

describe("repository command inventory", () => {
  test("selects maintained source packages and examples", () => {
    expect(selectedSourceBunProjects()).toHaveLength(6);
    expect(selectedSourcePythonProjects()).toHaveLength(5);
    expect(selectedExampleProjects()).toHaveLength(0);
  });

  test("summarizes every independent failure", () => {
    expect(
      aggregateFailures([
        { name: "format", code: 0 },
        { name: "unit tests", code: 1 },
        { name: "typecheck", code: 2 },
      ]),
    ).toEqual(["unit tests", "typecheck"]);
  });

  test("requires the full renderer set before generation checks", () => {
    expect(
      hasAllRendererConnections({
        template_servers: ["jinja", "handlebars", "mustache", "liquid"].map(
          (name) => ({ name }),
        ),
      }),
    ).toBe(true);
    expect(
      hasAllRendererConnections({ template_servers: [{ name: "jinja" }] }),
    ).toBe(false);
  });

  test("bounds concurrent tasks", async () => {
    let active = 0;
    let maximum = 0;
    await runBounded([1, 2, 3, 4, 5], 2, async () => {
      active++;
      maximum = Math.max(maximum, active);
      await Bun.sleep(5);
      active--;
    });
    expect(maximum).toBe(2);
  });
});

describe("dev API readiness", () => {
  test("uses the default and configured local Engine ports", () => {
    expect(configuredEnginePort({})).toBe(8750);
    expect(configuredEnginePort({ DRYV_ENGINE_PORT: "8751" })).toBe(8751);
    expect(() => configuredEnginePort({ DRYV_ENGINE_PORT: "0" })).toThrow(
      "DRYV_ENGINE_PORT must be an integer from 1 to 65535",
    );
  });

  test("preserves explicit color preferences for piped services", () => {
    expect(
      childColorEnvironment({ FORCE_COLOR: "1", NO_COLOR: "1" }),
    ).toMatchObject({
      FORCE_COLOR: "1",
      NO_COLOR: undefined,
    });
    expect(childColorEnvironment({ NO_COLOR: "1" })).toMatchObject({
      NO_COLOR: "1",
      FORCE_COLOR: undefined,
    });
  });

  test("waits for every API-owned renderer", () => {
    expect(
      hasExpectedRenderers({
        template_servers: ["jinja", "handlebars", "mustache", "liquid"].map(
          (name) => ({ name }),
        ),
      }),
    ).toBe(true);
    expect(
      hasExpectedRenderers({ template_servers: [{ name: "jinja" }] }),
    ).toBe(false);
    expect(hasExpectedRenderers(null)).toBe(false);
  });
});

test("full checks serialize shared service ports and retain independent failures", async () => {
  const events: string[] = [];
  let finishSource!: () => void;
  const sourceFinished = new Promise<void>((resolve) => {
    finishSource = resolve;
  });
  const result = runFullChecks({
    source: async () => {
      events.push("source");
      await sourceFinished;
      return false;
    },
    examples: async () => {
      events.push("examples");
      return true;
    },
    infrastructure: async () => {
      events.push("infrastructure");
      return true;
    },
  });
  await Promise.resolve();
  expect(events).toEqual(["infrastructure", "source"]);
  finishSource();
  expect(await result).toEqual({
    source: false,
    examples: true,
    infrastructure: true,
  });
  expect(events).toEqual(["infrastructure", "source", "examples"]);
});
