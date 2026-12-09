import { afterAll, expect, test } from "bun:test";
import {
  cpSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";

import { describeProbe, probeEngine } from "#root/src/engine/probe.js";
import {
  ensureEngine,
  LOCAL_MAX_REQUEST_SIZE_MB,
  throwawayEngineEnvironment,
} from "#root/src/engine/throwaway.js";
import {
  loadPackCatalog,
  resolvePacksRepo,
} from "#root/src/resources/catalog.js";

const cliRoot = path.resolve(import.meta.dir, "..");
const repoRoot = path.resolve(cliRoot, "..", "..");
const temporary: string[] = [];
function tmp(): string {
  const dir = mkdtempSync(path.join(os.tmpdir(), "dryv-starter-"));
  temporary.push(dir);
  return dir;
}
afterAll(() => {
  for (const dir of temporary) rmSync(dir, { recursive: true, force: true });
});

function packsCheckout(): string {
  const root = tmp();
  const pack = path.join(root, "packs", "inject", "backend", "nestjs");
  mkdirSync(pack, { recursive: true });
  writeFileSync(
    path.join(pack, "dryv.pack.yaml"),
    "version: dryv.pack/v1alpha1\nkey: inject.backend.nestjs\ninfo:\n  title: NestJS\n  version: 0.1.0\n",
  );
  return root;
}

test("the pack catalogue is found at the project root, never as packs/packs, whatever the shell directory", async () => {
  const repo = packsCheckout();
  const original = process.cwd();
  try {
    for (const cwd of [os.tmpdir(), repo, path.join(repo, "packs")]) {
      process.chdir(cwd);
      expect(await resolvePacksRepo(repo, {})).toBe(repo);
    }
  } finally {
    process.chdir(original);
  }
  const entries = await loadPackCatalog(undefined, repo);
  expect(entries.map((entry) => entry.id)).toEqual(["inject/backend/nestjs"]);
  expect(entries[0]).not.toHaveProperty("ref");
});

test("a project next to a packs checkout finds the sibling", async () => {
  const parent = tmp();
  mkdirSync(path.join(parent, "project"));
  cpSync(packsCheckout(), path.join(parent, "packs"), { recursive: true });
  expect(await resolvePacksRepo(path.join(parent, "project"), {})).toBe(
    path.join(parent, "packs"),
  );
});

test("a packs checkout further up is not picked up, and the error lists where it looked", async () => {
  const grandparent = packsCheckout();
  const project = path.join(grandparent, "work", "project");
  mkdirSync(project, { recursive: true });
  const error = await resolvePacksRepo(project, {}).catch((e: Error) => e);
  expect(error).toBeInstanceOf(Error);
  const message = (error as Error).message;
  expect(message).toContain("DRYV_PACKS_REPO");
  expect(message).toContain(project);
  expect(message).toContain(path.join(grandparent, "work", "packs"));
});

test("DRYV_PACKS_REPO wins and a bad value is an error", async () => {
  const repo = packsCheckout();
  expect(await resolvePacksRepo(tmp(), { DRYV_PACKS_REPO: repo })).toBe(repo);
  await expect(
    resolvePacksRepo(repo, { DRYV_PACKS_REPO: tmp() }),
  ).rejects.toThrow("is not a packs checkout");
  await expect(resolvePacksRepo(tmp(), {})).rejects.toThrow("DRYV_PACKS_REPO");
});

test("a server that is not a Dryv Engine is named as such, and is never replaced", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response("Request limit exceeded", { status: 429 }),
  });
  try {
    const url = `http://127.0.0.1:${server.port}`;
    const probe = await probeEngine(url);
    expect(probe.state).toBe("other");
    expect(describeProbe(url, probe)).toContain(
      "does not look like a Dryv Engine",
    );
    await expect(ensureEngine(url, true)).rejects.toThrow(
      "does not look like a Dryv Engine",
    );
  } finally {
    await server.stop(true);
  }
});

test("a caller-provided URL with nothing listening is an error, not a started Engine", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response(""),
  });
  const url = `http://127.0.0.1:${server.port}`;
  await server.stop(true);
  await expect(ensureEngine(url, true)).rejects.toThrow(
    "no local Engine is started",
  );
});

test("a Dryv Engine is recognised and sends no credentials", async () => {
  let authorization: string | null = "unset";
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: (request) => {
      authorization = request.headers.get("authorization");
      return Response.json({ kind: "DRYV_API", version: "9.9.9" });
    },
  });
  try {
    const probe = await probeEngine(`http://127.0.0.1:${server.port}`);
    expect(probe).toEqual({ state: "engine", version: "9.9.9" });
    expect(authorization).toBeNull();
  } finally {
    await server.stop(true);
  }
});

function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(directory, entry.name);
    return entry.isDirectory() ? sourceFiles(full) : [full];
  });
}

test("the CLI source has no Platform client, login or Engine key code", () => {
  const forbidden =
    /keyring|api\.dryvcode\.com|DRYV_PLATFORM_URL|DRYV_API_KEY|platform-auth|api\.auth|Bearer /;
  const offenders = [
    ...sourceFiles(path.join(cliRoot, "src")),
    ...sourceFiles(path.join(cliRoot, "shared")),
  ]
    .filter((file) => forbidden.test(readFileSync(file, "utf8")))
    .map((file) => path.relative(cliRoot, file));
  expect(offenders).toEqual([]);
});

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

test("a server that accepts connections but answers slowly is busy: no second Engine, a bounded wait, a clear message", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: async () => {
      await Bun.sleep(5000);
      return Response.json({ kind: "DRYV_API" });
    },
  });
  try {
    const url = `http://127.0.0.1:${server.port}`;
    expect((await probeEngine(url)).state).toBe("busy");
    // The local default URL is never reached here: a busy server is reported, not replaced.
    await expect(ensureEngine(url, false, { waitMs: 100 })).rejects.toThrow(
      "is busy",
    );
  } finally {
    await server.stop(true);
  }
}, 15_000);

test("a busy Engine that recovers within the wait is used", async () => {
  let calls = 0;
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: async () => {
      calls += 1;
      if (calls <= 1) await Bun.sleep(3000);
      return Response.json({ kind: "DRYV_API", version: "1" });
    },
  });
  try {
    await ensureEngine(`http://127.0.0.1:${server.port}`, false, {
      waitMs: 20_000,
    });
  } finally {
    await server.stop(true);
  }
}, 30_000);

test("a refused connection is down, not busy", async () => {
  const server = Bun.serve({
    port: 0,
    hostname: "127.0.0.1",
    fetch: () => new Response(""),
  });
  const url = `http://127.0.0.1:${server.port}`;
  await server.stop(true);
  const probe = await probeEngine(url);
  expect(probe.state).toBe("down");
});

test("the temporary Engine starts with a request limit above the 64 MiB default", () => {
  const environment = throwawayEngineEnvironment({});
  expect(environment.DRYV_API_MAX_REQUEST_SIZE_MB).toBe(
    LOCAL_MAX_REQUEST_SIZE_MB,
  );
  expect(Number(LOCAL_MAX_REQUEST_SIZE_MB)).toBeGreaterThan(256);
});

test("a request limit already in the environment is kept", () => {
  expect(
    throwawayEngineEnvironment({ DRYV_API_MAX_REQUEST_SIZE_MB: "128" })
      .DRYV_API_MAX_REQUEST_SIZE_MB,
  ).toBe("128");
});
