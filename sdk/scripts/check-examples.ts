#!/usr/bin/env bun
/**
 * Check every example project: install, typecheck, run its tests, analyze its clients.
 *
 *   bun sdk/scripts/check-examples.ts                      # all projects
 *   bun sdk/scripts/check-examples.ts quickstart          # some projects
 *   bun sdk/scripts/check-examples.ts --verify-generated   # also regenerate and require no diff
 *
 * --verify-generated runs `dryv generate` through the Dryv API (started here if none is
 * running) and fails when the checked-in generated code differs from what the packs produce.
 */
import { existsSync, readdirSync } from "node:fs";
import { cp, mkdir, mkdtemp, rm, symlink } from "node:fs/promises";
import { join, relative, resolve, sep } from "node:path";
import { cliCommand, skipWithoutCli } from "./cli.ts";

const REPO = resolve(import.meta.dir, "..");
const ROOT = resolve(REPO, "..");
const PROJECTS = join(REPO, "_examples", "projects");
const API_URL = process.env.DRYV_API_URL ?? "http://127.0.0.1:8750";

type Step = {
  readonly label: string;
  readonly command: string[];
  readonly cwd: string;
  readonly phase:
    | "install"
    | "trust"
    | "generation"
    | "generated-diff"
    | "project-check"
    | "web-install"
    | "web-check"
    | "dart-install"
    | "dart-check";
};

function run(step: Step): boolean {
  console.log(`  $ ${step.command.join(" ")}   (${step.label})`);
  const result = Bun.spawnSync(step.command, {
    cwd: step.cwd,
    env: process.env,
    stdout: "inherit",
    stderr: "inherit",
  });
  return result.exitCode === 0;
}

function isPython(project: string): boolean {
  return existsSync(join(project, "pyproject.toml"));
}

async function isolatedProject(project: string): Promise<string> {
  const name = project.slice(PROJECTS.length + 1);
  const temp = await mkdtemp(join(PROJECTS, `.dryv-check-${name}-`));
  const excluded = new Set([".git", ".dryv", "node_modules", ".venv"]);
  try {
    const prepare = join(project, "prepare.py");
    if (existsSync(prepare)) {
      // A project with a preparer (it creates inputs such as main.ir.yaml) is built by it, as its README says.
      await rm(temp, { recursive: true, force: true });
      const prepared = Bun.spawnSync(["python3", prepare, temp], {
        stdout: "ignore",
        stderr: "inherit",
      });
      if (prepared.exitCode !== 0)
        throw new Error(`prepare.py failed for isolated project ${name}`);
    } else
      await cp(project, temp, {
        recursive: true,
        filter(source) {
          const path = relative(project, source);
          if (path === "") return true;
          return !path.split(sep).some((segment) => excluded.has(segment));
        },
      });
    for (const name of ["node_modules"]) {
      const source = join(project, name);
      if (existsSync(source)) {
        await symlink(
          source,
          join(temp, name),
          name === "node_modules" ? "junction" : "dir",
        );
      }
    }
    for (const name of ["clients/web/node_modules"]) {
      const source = join(project, name);
      if (existsSync(source)) {
        await mkdir(join(temp, name, ".."), { recursive: true });
        await symlink(source, join(temp, name), "junction");
      }
    }
    const localPacks = join(project, ".dryv", "packs");
    if (existsSync(localPacks)) {
      await mkdir(join(temp, ".dryv"), { recursive: true });
      await cp(localPacks, join(temp, ".dryv", "packs"), { recursive: true });
    }
    const gitInit = Bun.spawnSync(["git", "init", "--quiet"], { cwd: temp });
    if (gitInit.exitCode !== 0)
      throw new Error(`could not initialize isolated project ${name}`);
    const gitAdd = Bun.spawnSync(["git", "add", "--all"], { cwd: temp });
    if (gitAdd.exitCode !== 0)
      throw new Error(`could not snapshot isolated project ${name}`);
    return temp;
  } catch (error) {
    await rm(temp, { recursive: true, force: true });
    throw error;
  }
}

function generatedPaths(_project: string): string[] {
  return ["src/_gen", "clients/dart/lib"];
}

function steps(
  project: string,
  verify: boolean,
  verificationRoot = project,
): Step[] {
  const plan: Step[] = [];
  const python = isPython(project);
  // Install first, as a user would: the CLI then finds the project's author SDK instead of
  // installing one itself and rewriting package.json.
  if (python) {
    plan.push({
      label: "install",
      command: ["uv", "sync", "--quiet", "--locked"],
      cwd: verificationRoot,
      phase: "install",
    });
  } else {
    plan.push({
      label: "install",
      command: ["bun", "install", "--frozen-lockfile"],
      cwd: ROOT,
      phase: "install",
    });
  }
  if (verify) {
    plan.push({
      label: "trust isolated example for generation",
      command: [...cliCommand(), "trust", "--root", verificationRoot, "--yes"],
      cwd: verificationRoot,
      phase: "trust",
    });
    const generate = [...cliCommand(), "generate", "--yes", "--api", API_URL];
    // Python-authored projects run the CLI inside their environment so it finds their compiler.
    plan.push({
      label: "regenerate",
      command: python
        ? ["uv", "run", "--project", verificationRoot, ...generate]
        : generate,
      cwd: verificationRoot,
      phase: "generation",
    });
    plan.push({
      label: "generated code is up to date",
      command: [
        "git",
        "diff",
        "--exit-code",
        "--stat",
        "--",
        ...generatedPaths(project),
      ],
      cwd: verificationRoot,
      phase: "generated-diff",
    });
  }
  if (python) {
    plan.push({
      label: "tests",
      command: ["uv", "run", "--quiet", "pytest", "-q"],
      cwd: verificationRoot,
      phase: "project-check",
    });
  } else if (existsSync(join(verificationRoot, "package.json"))) {
    // A project without its own package.json has nothing to typecheck; running `bun run check` there
    // would run the repository's own check from the root.
    plan.push({
      label: "typecheck and tests",
      command: ["bun", "run", "check"],
      cwd: verificationRoot,
      phase: "project-check",
    });
  }
  const web = join(verificationRoot, "clients", "web");
  if (existsSync(join(web, "package.json"))) {
    if (python) {
      plan.push({
        label: "web client install",
        command: ["bun", "install", "--frozen-lockfile"],
        cwd: ROOT,
        phase: "web-install",
      });
    }
    plan.push({
      label: "web client check",
      command: ["bun", "run", "check"],
      cwd: web,
      phase: "web-check",
    });
  }
  const dart = join(verificationRoot, "clients", "dart");
  if (existsSync(join(dart, "pubspec.yaml"))) {
    if (Bun.which("dart") !== null) {
      plan.push({
        label: "dart client dependencies",
        command: ["dart", "pub", "get"],
        cwd: dart,
        phase: "dart-install",
      });
      plan.push({
        label: "dart client analysis",
        command: ["dart", "analyze"],
        cwd: dart,
        phase: "dart-check",
      });
    }
  }
  return plan;
}

async function apiReachable(): Promise<boolean> {
  try {
    return (await fetch(`${API_URL}/`)).ok;
  } catch {
    return false;
  }
}

async function ensureApi(): Promise<(() => void) | null> {
  if (await apiReachable()) return null;
  const server = Bun.spawn(
    [
      "uv",
      "run",
      "dryv-api",
      "serve",
      "--port",
      new URL(API_URL).port || "8750",
    ],
    {
      cwd: join(ROOT, "source", "engine", "python", "api"),
      stdout: "ignore",
      stderr: "ignore",
    },
  );
  for (let attempt = 0; attempt < 120; attempt += 1) {
    if (await apiReachable()) return () => server.kill();
    await Bun.sleep(500);
  }
  server.kill();
  throw new Error(`Dryv API did not start at ${API_URL}`);
}

async function main(): Promise<number> {
  const args = process.argv.slice(2);
  const verify = args.includes("--verify-generated");
  if (verify) skipWithoutCli("generated-output verification");
  const named = args.filter((arg) => !arg.startsWith("--"));
  const projects = (
    named.length > 0
      ? named
      : readdirSync(PROJECTS, { withFileTypes: true })
          .filter(
            (entry) =>
              entry.isDirectory() &&
              !entry.name.startsWith(".dryv-check-") &&
              // core-journey installs the published packages; sdk/scripts/test-core-journey.ts runs it.
              entry.name !== "core-journey",
          )
          .map((entry) => entry.name)
  ).sort();

  const stopApi = verify ? await ensureApi() : null;
  const failures: string[] = [];
  const skips: string[] = [];
  try {
    for (const name of projects) {
      console.log(`\n▶ ${name}`);
      const project = join(PROJECTS, name);
      let verificationRoot = project;
      let isolated = !verify;
      if (verify) {
        try {
          verificationRoot = await isolatedProject(project);
          isolated = true;
        } catch (error) {
          failures.push(`${name}: isolated workspace setup`);
          console.error(
            `✖ ${name}: could not create isolated workspace: ${error instanceof Error ? error.message : String(error)}`,
          );
        }
      }
      if (!isolated) continue;
      const plan = steps(project, verify, verificationRoot);
      let installOk = false;
      let trustOk = !verify;
      let generationOk = !verify;
      let webInstallOk = !isPython(project);
      let dartInstallOk = false;
      let projectHadFailure = !isolated;
      for (const step of plan) {
        if (step.phase === "trust" && !isolated) {
          console.log(
            `  - skipped ${step.label}: isolated workspace unavailable`,
          );
          continue;
        }
        if (step.phase === "generation" && (!isolated || !trustOk)) {
          console.log(
            `  - skipped ${step.label}: generation prerequisites failed`,
          );
          continue;
        }
        if (step.phase === "generated-diff" && !generationOk) {
          console.log(`  - skipped ${step.label}: generation failed`);
          continue;
        }
        if (step.phase === "project-check" && !installOk) {
          console.log(`  - skipped ${step.label}: project install failed`);
          continue;
        }
        if (step.phase === "web-check" && !webInstallOk) {
          console.log(`  - skipped ${step.label}: web client install failed`);
          continue;
        }
        if (step.phase === "dart-check" && !dartInstallOk) {
          console.log(
            `  - skipped ${step.label}: Dart dependency install failed`,
          );
          continue;
        }
        const ok = run(step);
        if (!ok) {
          failures.push(`${name}: ${step.label}`);
          projectHadFailure = true;
        }
        if (step.phase === "install") installOk = ok;
        if (step.phase === "trust") trustOk = ok;
        if (step.label === "regenerate") generationOk = ok;
        if (step.phase === "web-install") webInstallOk = ok;
        if (step.phase === "dart-install") dartInstallOk = ok;
      }
      if (
        verificationRoot !== project &&
        process.env.DRYV_KEEP_CHECK_TMP !== "1"
      ) {
        await rm(verificationRoot, { recursive: true, force: true });
      } else if (verificationRoot !== project) {
        console.log(`Keeping isolated verification copy: ${verificationRoot}`);
      }
      if (
        existsSync(join(project, "clients", "dart", "pubspec.yaml")) &&
        Bun.which("dart") === null
      ) {
        skips.push(`${name}: Dart analysis (Dart SDK is not installed)`);
      }
      if (!projectHadFailure) {
        console.log(`✓ ${name}`);
      } else {
        console.error(`✖ ${name}: one or more checks failed`);
      }
    }
  } finally {
    stopApi?.();
  }
  if (failures.length > 0) {
    console.error(`\nFailed: ${failures.join(", ")}`);
  }
  if (skips.length > 0) console.log(`\nSkipped: ${skips.join(", ")}`);
  if (failures.length > 0) return 1;
  console.log(`\nAll ${projects.length} project(s) passed.`);
  return 0;
}

process.exit(await main());
