import { TESTS_ROOT } from "#repo/source/sdk/tests/support/paths.ts";
import { expect, test } from "bun:test";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { delimiter, join, resolve } from "node:path";
import {
  assertPortFree,
  childEnvironment,
  exampleEngineEnvironment,
  parseCommand,
  preparePacks,
  requireTools,
  resetExample,
  resolvePort,
  start,
  stopAll,
  styleSteps,
} from "#repo/source/sdk/commands/example.ts";

const SCRIPT = resolve(TESTS_ROOT, "../commands/example.ts");

test("runs by default and reads the action and --open", () => {
  const run = parseCommand(["todo"]);
  expect([run.action, run.open, run.example.defaultPort]).toEqual([
    "run",
    false,
    8001,
  ]);
  const test = parseCommand(["store", "test", "--open"]);
  expect([test.action, test.open, test.example.defaultPort]).toEqual([
    "test",
    true,
    8002,
  ]);
});

test("accepts install, and --fix only with check", () => {
  expect(parseCommand(["todo", "install"]).action).toBe("install");
  expect(parseCommand(["todo", "check"]).fix).toBe(false);
  expect(parseCommand(["todo", "check", "--fix"]).fix).toBe(true);
  expect(() => parseCommand(["todo", "test", "--fix"])).toThrow(
    "--fix only applies to check",
  );
});

test("formats and lints handwritten folders by language, writing only with --fix", () => {
  const directory = mkdtempSync(join(tmpdir(), "dryv-example-style-"));
  try {
    for (const file of [
      "app/main.py",
      "contracts/author.ts",
      "web/index.html",
      "_generated/api.py",
    ]) {
      mkdirSync(join(directory, file, ".."), { recursive: true });
      writeFileSync(join(directory, file), "");
    }
    const commands = (fix: boolean) =>
      styleSteps(directory, fix).map(({ command }) =>
        command.slice(1).join(" "),
      );
    expect(commands(false)).toEqual([
      "format --check app",
      "check app",
      "--check contracts web",
    ]);
    expect(commands(true)).toEqual([
      "check --fix app",
      "format app",
      "--write contracts web",
    ]);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});

test("rejects unknown examples, actions and extra arguments", () => {
  expect(() => parseCommand([])).toThrow("Usage:");
  expect(() => parseCommand(["../packs", "reset"])).toThrow("Unknown example");
  expect(() => parseCommand(["constructor"])).toThrow("Unknown example");
  expect(() => parseCommand(["todo", "deploy"])).toThrow("Unknown arguments");
  expect(() => parseCommand(["todo", "test", "extra"])).toThrow(
    "Unknown arguments",
  );
});

test("an unknown example exits non-zero with one line", () => {
  const result = Bun.spawnSync(["bun", SCRIPT, "nope"]);
  expect(result.exitCode).toBe(1);
  const lines = result.stderr.toString().trim().split("\n");
  expect(lines).toHaveLength(1);
  expect(lines[0]).toContain('Unknown example "nope"');
});

test("PORT overrides the default and must be a port number", () => {
  expect(resolvePort(8001, {})).toBe(8001);
  expect(resolvePort(8001, { PORT: "9000" })).toBe(9000);
  for (const PORT of ["web", "0", "70000", "80.5"])
    expect(() => resolvePort(8001, { PORT })).toThrow("PORT must be");
});

test("names the missing tool", () => {
  expect(() =>
    requireTools((tool) => (tool === "uv" ? null : `/bin/${tool}`)),
  ).toThrow("Missing uv");
});

test("example generation selects a private Engine port unless the caller chose an API or client", async () => {
  const env = await exampleEngineEnvironment({});
  const port = Number(env.DRYV_EXAMPLE_ENGINE_PORT);
  expect(port).toBeGreaterThan(0);
  await assertPortFree(port);
  expect(
    await exampleEngineEnvironment({ DRYV_API_URL: "http://127.0.0.1:9876" }),
  ).toEqual({});
  expect(await exampleEngineEnvironment({ DRYV_CLI: "/opt/dryv" })).toEqual({});
});

test("a busy port is reported", async () => {
  const server = createServer();
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  const address = server.address();
  if (address === null || typeof address === "string")
    throw new Error("no port");
  try {
    await expect(assertPortFree(address.port)).rejects.toThrow(
      `Port ${address.port} is already in use`,
    );
  } finally {
    server.close();
  }
});

test("the repository compilers come before any installed dryv-py or dryv-ts", () => {
  const env = childEnvironment({ PATH: "/stale", VIRTUAL_ENV: "/other" });
  const [first, second, third] = (env.PATH ?? "").split(delimiter);
  expect(first).toEndWith("python/compiler/.venv/bin");
  expect(second).toEndWith("typescript/compiler/bin");
  expect(third).toBe("/stale");
  expect(env.VIRTUAL_ENV).toBeUndefined();
});

test("reset deletes only generated output and data", () => {
  const directory = mkdtempSync(join(tmpdir(), "dryv-example-reset-"));
  try {
    for (const name of ["_generated", "data", "app", "contracts"])
      mkdirSync(join(directory, name));
    resetExample(directory);
    expect(
      ["_generated", "data", "app", "contracts"].map((name) =>
        existsSync(join(directory, name)),
      ),
    ).toEqual([false, false, true, true]);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});

test("stopping also stops processes started by a child", async () => {
  const child = start(["sh", "-c", "sleep 30 & wait"], tmpdir());
  await Bun.sleep(200);
  await stopAll();
  await child.exit;
  expect(() => process.kill(-(child.pid ?? 0), 0)).toThrow();
});

test("why takes exactly one generated path", () => {
  expect(parseCommand(["todo", "why", "_generated/db/schema.sql"]).path).toBe(
    "_generated/db/schema.sql",
  );
  expect(() => parseCommand(["todo", "why"])).toThrow("needs a generated path");
  expect(() => parseCommand(["todo", "why", "a", "b"])).toThrow(
    "Unknown arguments",
  );
});

test("copies the packs only for a project that names .packs, and lets git list them", () => {
  const directory = mkdtempSync(join(tmpdir(), "dryv-example-"));
  try {
    Bun.spawnSync(["git", "init", "-q"], { cwd: directory });
    writeFileSync(join(directory, ".gitignore"), ".packs/\n");
    writeFileSync(join(directory, "dryv.yaml"), "sources: {}\n");
    expect(preparePacks(directory)).toEqual({});
    expect(existsSync(join(directory, ".packs"))).toBe(false);

    writeFileSync(join(directory, "dryv.yaml"), "path: .packs\n");
    const env = preparePacks(directory);
    const list = (extra: NodeJS.ProcessEnv) =>
      Bun.spawnSync(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        { cwd: directory, env: { ...process.env, ...extra } },
      ).stdout.toString();
    expect(list(env)).toContain(".packs/web/dryv.pack.yaml");
    expect(list(env)).toContain("dryv.yaml");
    // The project's own index is left alone.
    expect(list({})).not.toContain(".packs/");
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});
