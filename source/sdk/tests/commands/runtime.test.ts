import { expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import {
  availableSetupDefaults,
  parseSetupOptions,
  readSetupCache,
  setupRuntimeSupported,
  setupUvCommands,
} from "#repo/source/sdk/commands/orchestrate.ts";

test("setup accepts independent runtime, Python manager and paths with spaces", () => {
  expect(
    parseSetupOptions([
      "--runtime",
      "deno",
      "--python-manager",
      "pip",
      "--python",
      "/tools/python 3/bin/python",
      "--venv",
      "local tools/env",
    ]),
  ).toEqual({
    runtime: "deno",
    pythonManager: "pip",
    python: "/tools/python 3/bin/python",
    environment: "local tools/env",
  });
  expect(
    parseSetupOptions(["--runtime", "node", "--python-manager", "uv"])
      .pythonManager,
  ).toBe("uv");
  for (const args of [
    ["--runtime", "unknown"],
    ["--python-manager", "system"],
    ["--venv"],
    ["--python"],
    ["--ignore-errors"],
  ]) {
    expect(() => parseSetupOptions(args)).toThrow("Invalid setup option");
  }
});

test("setup rejects versions below the documented minimum", () => {
  expect(setupRuntimeSupported("node", "v22.17.0")).toBe(false);
  expect(setupRuntimeSupported("node", "v22.18.0")).toBe(true);
  expect(setupRuntimeSupported("bun", "1.4.1")).toBe(false);
  expect(setupRuntimeSupported("bun", "1.4.2")).toBe(true);
  expect(setupRuntimeSupported("deno", "deno 2.5.5")).toBe(false);
  expect(setupRuntimeSupported("deno", "deno 2.5.6 (stable)")).toBe(true);
  expect(setupRuntimeSupported("node", "not a version")).toBe(false);
});

test("setup accepts newer Node patch, minor and major releases without an upper cap", () => {
  for (const version of [
    "v22.18.1",
    "v22.19.0",
    "v23.0.0",
    "v24.0.0",
    "v26.0.0",
  ])
    expect(setupRuntimeSupported("node", version)).toBe(true);
  for (const version of ["v20.99.99", "v21.99.99", "v22.17.99"])
    expect(setupRuntimeSupported("node", version)).toBe(false);
});

test("setup reuses validated preferences and explicit flags override them", () => {
  const directory = mkdtempSync(join(tmpdir(), "dryv setup cache "));
  const path = join(directory, "setup.json");
  try {
    expect(readSetupCache(path)).toEqual({});
    const cached = {
      runtime: "node",
      pythonManager: "pip",
      python: "/tools/python",
      environment: "tool env",
    } as const;
    writeFileSync(path, JSON.stringify(cached));
    expect(readSetupCache(path)).toEqual(cached);
    expect(
      parseSetupOptions(
        ["--python-manager", "uv", "--venv", "new env"],
        readSetupCache(path),
      ),
    ).toMatchObject({
      pythonManager: "uv",
      environment: "new env",
    });
    writeFileSync(path, '{"runtime":"shell code", "pythonManager":"pip"}');
    expect(readSetupCache(path)).toEqual({});
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});

test("setup detects available Python and falls back from unavailable uv without changing explicit choices", () => {
  const probe = (executable: string) =>
    executable === "python"
      ? { status: 0, stdout: "cpython 3.14\n" }
      : { status: 1, stdout: "" };
  const defaults = availableSetupDefaults(
    { pythonManager: "uv", python: "/missing/python" },
    probe,
  );
  expect(defaults).toMatchObject({ pythonManager: "pip", python: "python" });
  expect(
    parseSetupOptions(["--python-manager", "uv"], defaults).pythonManager,
  ).toBe("uv");
  const withUv = (executable: string) =>
    executable === "uv"
      ? { status: 0, stdout: "uv 0.9.0\n" }
      : probe(executable);
  expect(availableSetupDefaults({}, withUv).pythonManager).toBe("uv");
  expect(
    availableSetupDefaults({ pythonManager: "pip" }, withUv).pythonManager,
  ).toBe("pip");
});

test("uv creates and syncs with the Python that setup checked even when uv would resolve python3 differently", () => {
  const checked = "/usr/local/Python 3.14/bin/python3";
  const commands = setupUvCommands("python3", "checkout env", (args) => {
    expect(args).toEqual([
      "python3",
      "-c",
      "import sys; print(sys.executable)",
    ]);
    return checked;
  });
  expect(commands.venv).toEqual([
    "uv",
    "venv",
    "--python",
    checked,
    "checkout env",
  ]);
  expect(commands.sync).toEqual([
    "uv",
    "sync",
    "--locked",
    "--python",
    checked,
  ]);
});

test("launcher reuses cache, skips unsupported runtimes and preserves explicit runtime failures", () => {
  const directory = mkdtempSync(join(tmpdir(), "dryv runtime choice "));
  try {
    mkdirSync(join(directory, ".dryv"));
    const helper = pathToFileURL(
      resolve("source/sdk/commands/launch.mjs"),
    ).href;
    const fixture = join(directory, "launch.mjs");
    writeFileSync(
      fixture,
      `import { launch } from ${JSON.stringify(helper)}; process.exitCode = launch(process.argv.slice(2), process.env, ${JSON.stringify(directory)});`,
    );
    const executable = (runtime: string, version: string) =>
      writeFileSync(
        join(directory, runtime),
        `#!/bin/sh\nif [ "$1" = --version ]; then echo '${version}'; exit 0; fi\nprintf '%s\\n' '${runtime}' "$@"\nexit 23\n`,
        { mode: 0o755 },
      );
    executable("bun", "1.4.2");
    executable("node", "22.18.0");
    executable("deno", "2.5.6");
    const run = (args: string[], runtime = "") =>
      Bun.spawnSync([process.execPath, fixture, ...args], {
        env: { ...process.env, PATH: directory, DRYV_RUNTIME: runtime },
      });
    writeFileSync(
      join(directory, ".dryv/setup.json"),
      JSON.stringify({ runtime: "node" }),
    );
    const cached = run(["--entry", "cli", "plan", "one argument"]);
    expect(cached.exitCode).toBe(23);
    expect(cached.stdout.toString().trim().split("\n")).toEqual([
      "node",
      join(directory, "source/cli/dist/bin/dryv.js"),
      "plan",
      "one argument",
    ]);
    expect(
      run(["--entry", "cli"], "deno").stdout.toString().split("\n").slice(0, 3),
    ).toEqual(["deno", "run", "-A"]);
    executable("node", "22.17.0");
    expect(run(["--entry", "cli"]).stdout.toString().startsWith("bun\n")).toBe(
      true,
    );
    const explicit = run(["setup", "--runtime", "node"]);
    expect(explicit.exitCode).toBe(1);
    expect(explicit.stderr.toString()).toContain("No supported node runtime");
    executable("node", "22.18.0");
    expect(
      run(["setup", "--runtime", "node", "--runtime", "deno"]).exitCode,
    ).toBe(23);
    executable("bun", "1.0.0");
    expect(run(["setup"]).stdout.toString().startsWith("deno\nrun\n-A\n")).toBe(
      true,
    );
    expect(run(["setup", "--runtime", "node"]).stderr.toString()).toContain(
      "npm >=10.9.3",
    );
    expect(run(["--entry", "dev"], "deno").stderr.toString()).toContain(
      "requires Bun",
    );
    rmSync(join(directory, "bun"));
    rmSync(join(directory, "node"));
    expect(
      run(["--entry", "cli"]).stdout.toString().startsWith("deno\nrun\n-A\n"),
    ).toBe(true);
    writeFileSync(join(directory, ".dryv/setup.json"), "broken JSON");
    const invalid = run(["--entry", "cli"]);
    expect(invalid.exitCode).toBe(23);
    expect(invalid.stderr.toString()).toContain(
      "Ignoring unreadable setup cache",
    );
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});
