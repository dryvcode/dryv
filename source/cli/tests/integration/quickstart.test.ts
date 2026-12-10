import { afterEach, expect, test } from "bun:test";
import { cpSync } from "node:fs";
import path from "node:path";

import { TESTS_ROOT } from "#root/tests/support/paths.ts";
const cliRoot = path.resolve(TESTS_ROOT, "..");
const repoRoot = path.resolve(cliRoot, "..", "..");
import { temporaryDirectories } from "#root/tests/support/workspace.ts";
const temporary = temporaryDirectories();
const tmp = temporary.create;
afterEach(temporary.cleanup);
const hasUv = Bun.which("uv") !== null;

test.skipIf(!hasUv)(
  "plan and generate --dry-run work on the quickstart sample with no keys and no Platform",
  async () => {
    const project = tmp();
    cpSync(
      path.join(
        repoRoot,
        "source",
        "engine",
        "python",
        "engine",
        "tests",
        "fixtures",
        "projects",
        "quickstart",
      ),
      project,
      { recursive: true },
    );
    const env = {
      ...process.env,
      DRYV_STATE_HOME: tmp(),
      DRYV_HOME: tmp(),
    } as Record<string, string>;
    delete env.DRYV_API_URL;
    delete env.DRYV_API_KEY;
    const run = (...args: string[]) =>
      Bun.spawnSync(
        [
          "bun",
          path.join(cliRoot, "bin", "dryv.ts"),
          ...args,
          "--root",
          project,
        ],
        { cwd: tmp(), env },
      );
    for (const command of [
      ["git", "init", "-q"],
      ["git", "add", "-A"],
    ])
      Bun.spawnSync(command, { cwd: project });
    expect(run("trust", "--yes").exitCode).toBe(0);
    const validate = run("validate");
    expect(validate.exitCode).toBe(0);
    const plan = run("plan");
    expect(plan.stdout.toString()).toContain("generated/user.txt");
    expect(plan.exitCode).toBe(0);
    const generate = run("generate", "--dry-run");
    expect(generate.stdout.toString()).toContain("2 create");
    // Exit code 2 means "changes pending", which a dry run on a fresh project reports.
    expect(generate.exitCode).toBe(2);
  },
  180_000,
);

test("the real CLI names a foreign server given with --api and starts no Engine", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response("Request limit exceeded", { status: 429 }),
  });
  try {
    const project = tmp();
    const url = `http://127.0.0.1:${server.port}`;
    // Async spawn: the fake server runs in this process and must keep answering.
    const child = Bun.spawn(
      [
        "bun",
        path.join(cliRoot, "bin", "dryv.ts"),
        "validate",
        "--api",
        url,
        "--root",
        project,
      ],
      {
        cwd: tmp(),
        env: { ...process.env, DRYV_HOME: tmp(), DRYV_STATE_HOME: tmp() },
        stdout: "pipe",
        stderr: "pipe",
      },
    );
    const [out, err, code] = await Promise.all([
      new Response(child.stdout).text(),
      new Response(child.stderr).text(),
      child.exited,
    ]);
    const output = out + err;
    const result = { exitCode: code };
    expect(result.exitCode).not.toBe(0);
    expect(output).toContain("does not look like a Dryv Engine");
    expect(output).toContain(`127.0.0.1:${server.port}`);
    expect(output).not.toContain("starting a temporary");
  } finally {
    await server.stop(true);
  }
});
