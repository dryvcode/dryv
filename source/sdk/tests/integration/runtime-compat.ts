/** A real generation journey, run by the selected runtime after portable setup. */
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import {
  closeSync,
  cpSync,
  existsSync,
  mkdtempSync,
  openSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import YAML from "yaml";

interface RuntimeSetup {
  readonly python: string;
  readonly templateServer: string;
}
interface RuntimeFixtureUsage {
  sources: {
    authoring: {
      ir: {
        type: "ir" | "typescript" | "python";
        path: string;
        entrypoint?: string;
      };
    };
  };
  commands?: Array<{ id: string; run: string[] }>;
  actions?: {
    format: { stage: "files"; extensions: string[]; commands: string[] };
  };
  destinations: { output: { path: string; actions?: Array<{ $ref: string }> } };
}

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../../../..");
const temporary = mkdtempSync(join(tmpdir(), "dryv runtime "));
const runtime = process.execPath;
const js = (file: string, ...args: string[]) => [
  runtime,
  ...(process.versions.deno ? ["run", "-A"] : []),
  file,
  ...args,
];
const setup: RuntimeSetup = JSON.parse(
  readFileSync(join(root, ".dryv/runtime.json"), "utf8"),
);
const bin = dirname(setup.python);
const env: NodeJS.ProcessEnv = {
  ...process.env,
  PATH: `${bin}${process.platform === "win32" ? ";" : ":"}${process.env.PATH ?? ""}`,
  DRYV_PROJECT_PYTHON: setup.python,
  DRYV_HOME: join(temporary, "state"),
};
delete env.DRYV_API_URL;
const listener = createServer();
await new Promise<void>((done) => listener.listen(0, "127.0.0.1", done));
const address = listener.address();
assert(address && typeof address === "object");
const port = address.port;
await new Promise<void>((done, reject) =>
  listener.close((error) => (error ? reject(error) : done())),
);
const url = `http://127.0.0.1:${port}`;
const engineLogPath = join(temporary, "engine.log");
const engineLogFd = openSync(engineLogPath, "w");
const engine = spawn(
  join(bin, process.platform === "win32" ? "dryv-api.exe" : "dryv-api"),
  [
    "serve",
    "--host",
    "127.0.0.1",
    "--port",
    String(port),
    "--template-server",
    setup.templateServer,
  ],
  {
    cwd: root,
    env,
    detached: process.platform !== "win32",
    stdio: ["ignore", engineLogFd, engineLogFd],
  },
);
closeSync(engineLogFd);
const engineLog = () => readFileSync(engineLogPath, "utf8").slice(-12000);
const exited = new Promise<void>((done) => {
  engine.once("exit", () => done());
  engine.once("error", () => done());
});
const run = (command: readonly string[], cwd: string, expected = 0) => {
  const [executable, ...args] = command;
  assert(executable);
  const result = spawnSync(executable, args, {
    cwd,
    env,
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  });
  assert.equal(
    result.status,
    expected,
    `${command.join(" ")}\n${result.stdout}\n${result.stderr}\n${engineLog()}`,
  );
  return result.stdout;
};
try {
  let ready = false;
  for (let attempt = 0; attempt < 120; attempt++) {
    if (engine.exitCode !== null) throw new Error(engineLog());
    try {
      ready = (await fetch(url)).ok;
    } catch {
      /* startup */
    }
    if (ready) break;
    await new Promise((done) => setTimeout(done, 250));
  }
  assert(ready, engineLog());
  for (const language of ["ir", "typescript", "python"] as const) {
    const project = join(temporary, language);
    cpSync(
      join(
        root,
        "source/engine/python/engine/tests/fixtures/projects/quickstart",
      ),
      project,
      { recursive: true },
    );
    cpSync(
      join(root, "source/sdk/tests/fixtures/projects/runtime-compat"),
      join(project, "contracts"),
      { recursive: true },
    );
    // Reuse the same installed, pinned SDK without network installs in each test project.
    symlinkSync(
      join(root, "node_modules"),
      join(project, "node_modules"),
      process.platform === "win32" ? "junction" : "dir",
    );
    writeFileSync(
      join(project, "package.json"),
      JSON.stringify({
        name: "dryv-runtime-compat",
        type: "module",
        devDependencies: { "@dryvcode/author": ">=0.1.0,<0.2" },
      }),
    );
    writeFileSync(
      join(project, "pyproject.toml"),
      '[project]\nname = "dryv-runtime-compat"\nversion = "0.0.0"\nrequires-python = ">=3.11"\ndependencies = ["dryv-author>=0.1.0,<0.2"]\n',
    );
    writeFileSync(
      join(project, ".gitignore"),
      "node_modules/\ndryv/staging/\n",
    );
    const usage: RuntimeFixtureUsage = YAML.parse(
      readFileSync(join(project, "dryv.yaml"), "utf8"),
    );
    if (language !== "ir")
      usage.sources.authoring.ir = {
        type: language,
        path: "contracts",
        entrypoint: `author.${language === "python" ? "py" : "ts"}`,
      };
    usage.commands = [
      { id: "format", run: js("contracts/format.ts", "$(files)") },
    ];
    usage.actions = {
      format: { stage: "files", extensions: [".txt"], commands: ["format"] },
    };
    usage.destinations.output.actions = [{ $ref: "#/actions/format" }];
    writeFileSync(join(project, "dryv.yaml"), YAML.stringify(usage));
    run(["git", "init", "-q"], project);
    run(["git", "add", "-A"], project);
    const cli = (...args: string[]) =>
      js(
        join(root, "source/cli/dist/bin/dryv.js"),
        ...args,
        "--root",
        project,
        "--api",
        url,
        "--json",
        "--no-input",
      );
    run(cli("trust", "--yes"), temporary);
    run(cli("validate"), temporary);
    run(cli("plan"), temporary);
    run(cli("generate", "--dry-run"), temporary, 2);
    assert(!existsSync(join(project, "generated/user.txt")));
    run(cli("generate", "--yes"), temporary);
    assert.match(
      readFileSync(join(project, "generated/user.txt"), "utf8"),
      /^SCHEMA USER IN GROUP /,
    );
    run(cli("generate", "--check"), temporary);
    assert(!existsSync(join(project, "dryv/staging")));
    console.log(
      `PASS ${language}: validate, plan, dry-run, generate, formatting and repeat check (${process.versions.deno ?? process.versions.bun ?? process.versions.node})`,
    );
  }
} finally {
  if (engine.pid !== undefined && process.platform !== "win32") {
    try {
      process.kill(-engine.pid, "SIGTERM");
    } catch {
      /* exited */
    }
  } else engine.kill();
  await Promise.race([exited, new Promise((done) => setTimeout(done, 5000))]);
  if (engine.exitCode === null) {
    if (engine.pid !== undefined && process.platform !== "win32") {
      try {
        process.kill(-engine.pid, "SIGKILL");
      } catch {
        /* exited */
      }
    } else engine.kill("SIGKILL");
  }
  rmSync(temporary, { recursive: true, force: true });
}
