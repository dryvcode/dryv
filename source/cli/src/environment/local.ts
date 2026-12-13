import { execFile } from "node:child_process";
import { mkdir, readFile, stat, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { promisify } from "node:util";
import { assertProjectResourceIncluded } from "#root/shared/project-config.js";

import {
  ENVIRONMENT_PROTOCOL_VERSION,
  type EnvironmentCapabilitiesWire,
  type EnvironmentExecutionResult,
  type EnvironmentRequirementWire,
  type ExecutableFactWire,
  type PackageFactWire,
  type ProviderFactWire,
} from "#root/src/contracts/environment.js";
import {
  executableCommand,
  which as findExecutable,
} from "#root/src/platform/process.js";

const execFileAsync = promisify(execFile);

export const LOCAL_ENVIRONMENT_OPERATIONS = Object.freeze([
  "executable.resolve",
  "executable.version",
  "package.inspect",
  "package.install",
  "provider.ensure",
  "resource.read",
] as const);

export interface LocalEnvironmentOptions {
  readonly root: string;
  readonly approveMutation?: (reason: string) => Promise<boolean>;
  readonly dryvHome?: string;
}

function safeName(value: string): string {
  return value.replace(/[^A-Za-z0-9._-]+/g, "_");
}

async function exists(value: string): Promise<boolean> {
  try {
    await stat(value);
    return true;
  } catch {
    return false;
  }
}

function executableInVenv(root: string, executable: string): string {
  return process.platform === "win32"
    ? path.join(root, "Scripts", `${executable}.exe`)
    : path.join(root, "bin", executable);
}

function pythonInVenv(root: string): string {
  return process.platform === "win32"
    ? path.join(root, "Scripts", "python.exe")
    : path.join(root, "bin", "python");
}

function projectNpmExecutable(root: string, executable: string): string {
  return process.platform === "win32"
    ? path.join(root, "node_modules", ".bin", `${executable}.cmd`)
    : path.join(root, "node_modules", ".bin", executable);
}

function which(executable: string): string | null {
  return findExecutable(executable, { PATH: process.env.PATH ?? "" });
}

const PACKAGE_MARKERS: Readonly<Record<string, string>> = {
  npm: "package.json",
  pypi: "pyproject.toml",
  cargo: "Cargo.toml",
};

/**
 * The directory a package is inspected and installed in: the nearest directory at or above `workspace` (inside
 * the project) that holds the ecosystem's manifest, else the project root. A project whose authoring source has
 * its own package.json gets the SDK there, not at the repository root.
 */
export async function packageDirectory(
  root: string,
  ecosystem: string,
  workspace: string | undefined,
): Promise<string> {
  const marker = PACKAGE_MARKERS[ecosystem];
  if (marker === undefined || workspace === undefined) return root;
  const base = path.resolve(root);
  let directory = path.resolve(base, workspace);
  if (directory !== base && !directory.startsWith(base + path.sep)) return root;
  while (true) {
    if (
      await stat(path.join(directory, marker)).then(
        () => true,
        () => false,
      )
    )
      return directory;
    if (directory === base) return root;
    directory = path.dirname(directory);
  }
}

export type NodePackageManager = "npm" | "pnpm" | "yarn" | "bun" | "deno";

const DEV_INSTALL_ARGS: Record<NodePackageManager, readonly string[]> = {
  npm: ["install", "--save-dev"],
  pnpm: ["add", "--save-dev"],
  yarn: ["add", "--dev"],
  bun: ["add", "--dev"],
  deno: ["add", "--dev"],
};

/**
 * The package manager a project already uses: its lockfile, then package.json's `packageManager`,
 * then Bun when it's installed, else npm.
 */
export async function projectPackageManager(
  root: string,
): Promise<NodePackageManager> {
  const lockfiles: ReadonlyArray<readonly [string, NodePackageManager]> = [
    ["pnpm-lock.yaml", "pnpm"],
    ["yarn.lock", "yarn"],
    ["bun.lock", "bun"],
    ["bun.lockb", "bun"],
    ["package-lock.json", "npm"],
    ["deno.lock", "deno"],
  ];
  for (const [file, manager] of lockfiles) {
    if (await exists(path.join(root, file))) return manager;
  }
  try {
    const manifest = JSON.parse(
      await readFile(path.join(root, "package.json"), "utf8"),
    ) as {
      packageManager?: unknown;
    };
    if (typeof manifest.packageManager === "string") {
      const name = manifest.packageManager.split("@")[0];
      if (
        name === "npm" ||
        name === "pnpm" ||
        name === "yarn" ||
        name === "bun" ||
        name === "deno"
      )
        return name;
    }
  } catch {
    // No readable package.json: fall through to what's installed.
  }
  if (process.versions.deno !== undefined) return "deno";
  return which("bun") !== null ? "bun" : "npm";
}

function parseVersion(value: string): readonly number[] {
  const matched = value
    .trim()
    .replace(/^v/, "")
    .match(/^\d+(?:\.\d+)*/)?.[0];
  if (matched === undefined) return [];
  return matched.split(".").map((part) => Number(part));
}

function compareVersions(left: string, right: string): number {
  const a = parseVersion(left);
  const b = parseVersion(right);
  if (a.length === 0 || b.length === 0) return Number.NaN;
  for (let index = 0; index < Math.max(a.length, b.length); index += 1) {
    const difference = (a[index] ?? 0) - (b[index] ?? 0);
    if (difference !== 0) return difference < 0 ? -1 : 1;
  }
  return 0;
}

/**
 * Conservative compatibility check for the range forms Dryv manifests
 * currently emit: comma/space separated < <= > >= == constraints.
 */
export function satisfiesVersion(version: string, constraint: string): boolean {
  const normalized = constraint.trim();
  if (!normalized || normalized === "*") return true;
  const clauses = normalized.split(/[ ,]+/).filter(Boolean);
  for (const clause of clauses) {
    const match = clause.match(/^(>=|<=|==|=|>|<)?\s*(\d+(?:\.\d+)*)$/);
    if (match === null) return false;
    const operator = match[1] ?? "=";
    const target = match[2];
    if (target === undefined) return false;
    const compared = compareVersions(version, target);
    if (Number.isNaN(compared)) return false;
    if (operator === ">=" && compared < 0) return false;
    if (operator === "<=" && compared > 0) return false;
    if (operator === ">" && compared <= 0) return false;
    if (operator === "<" && compared >= 0) return false;
    if ((operator === "=" || operator === "==") && compared !== 0) return false;
  }
  return true;
}

async function projectPython(root: string): Promise<string | null> {
  if (process.env.DRYV_PROJECT_PYTHON) return process.env.DRYV_PROJECT_PYTHON;
  if (process.env.VIRTUAL_ENV) {
    const active = pythonInVenv(process.env.VIRTUAL_ENV);
    if (await exists(active)) return active;
  }
  for (const name of [".venv", "venv"]) {
    const candidate = pythonInVenv(path.join(root, name));
    if (await exists(candidate)) return candidate;
  }
  return which("python3") ?? which("python");
}

async function exec(
  executable: string,
  args: readonly string[],
  options: { readonly cwd?: string; readonly maxBuffer?: number } = {},
): Promise<{ stdout: string; stderr: string }> {
  const base = {
    encoding: "utf8" as const,
    maxBuffer: options.maxBuffer ?? 16 * 1024 * 1024,
  };
  const result =
    options.cwd === undefined
      ? await execFileAsync(executable, [...args], base)
      : await execFileAsync(executable, [...args], {
          ...base,
          cwd: options.cwd,
        });
  return { stdout: result.stdout, stderr: result.stderr };
}

function versionFromOutput(value: string): string | null {
  const matched = value.trim().match(/(?:^|\s)v?(\d+(?:\.\d+)*)(?=\s|$)/);
  return matched?.[1] ?? null;
}

async function compatibleExecutable(
  executable: string,
  expectedVersion: string,
): Promise<string | null> {
  if (!(await exists(executable))) return null;
  try {
    const [runtime, ...args] = executableCommand(executable, ["--version"]);
    const { stdout, stderr } = await exec(runtime, args);
    const version = versionFromOutput(stdout || stderr);
    if (version !== null && compareVersions(version, expectedVersion) === 0)
      return executable;
  } catch {
    // A non-versioned or incompatible executable must not satisfy provider.ensure.
  }
  return null;
}

/** The provider installed in the project's own Python environment, when it has the wanted version. */
async function compatibleProjectPypiExecutable(
  root: string,
  executableName: string,
  expectedVersion: string,
): Promise<string | null> {
  const python = await projectPython(root);
  if (python === null || !path.isAbsolute(python)) return null;
  const name =
    process.platform === "win32" ? `${executableName}.exe` : executableName;
  return await compatibleExecutable(
    path.join(path.dirname(python), name),
    expectedVersion,
  );
}

async function compatibleExecutableOnPath(
  executableName: string,
  expectedVersion: string,
): Promise<string | null> {
  const resolved = which(executableName);
  return resolved === null
    ? null
    : await compatibleExecutable(resolved, expectedVersion);
}

interface NpmExecutableManifest {
  readonly bin?: string | Readonly<Record<string, string>>;
}

async function compatibleProjectNpmExecutable(
  root: string,
  packageName: string,
  executableName: string,
  expectedVersion: string,
): Promise<string | null> {
  const shim = await compatibleExecutable(
    projectNpmExecutable(root, executableName),
    expectedVersion,
  );
  if (shim !== null) return shim;
  // Deno and manually linked source packages need not create node_modules/.bin shims.
  const packageRoot = path.join(root, "node_modules", packageName);
  try {
    const manifest: NpmExecutableManifest = JSON.parse(
      await readFile(path.join(packageRoot, "package.json"), "utf8"),
    );
    const target =
      typeof manifest.bin === "string"
        ? manifest.bin
        : manifest.bin?.[executableName];
    if (target === undefined) return null;
    const resolved = path.resolve(packageRoot, target);
    if (!resolved.startsWith(packageRoot + path.sep)) return null;
    return await compatibleExecutable(resolved, expectedVersion);
  } catch {
    return null;
  }
}

async function inspectPypi(
  root: string,
  packageName: string,
  constraint: string,
): Promise<PackageFactWire> {
  const python = await projectPython(root);
  if (python === null) {
    return {
      ecosystem: "pypi",
      package: packageName,
      scope: "project",
      installed: false,
      versionConstraint: constraint,
      satisfiesConstraint: false,
    };
  }
  const script =
    "import importlib.metadata,sys; " +
    "name=sys.argv[1]; " +
    "\ntry: print(importlib.metadata.version(name))" +
    "\nexcept importlib.metadata.PackageNotFoundError: raise SystemExit(3)";
  try {
    const { stdout } = await exec(python, ["-c", script, packageName], {
      cwd: root,
    });
    const version = stdout.trim();
    return {
      ecosystem: "pypi",
      package: packageName,
      scope: "project",
      installed: true,
      version,
      versionConstraint: constraint,
      satisfiesConstraint: satisfiesVersion(version, constraint),
    };
  } catch {
    return {
      ecosystem: "pypi",
      package: packageName,
      scope: "project",
      installed: false,
      versionConstraint: constraint,
      satisfiesConstraint: false,
    };
  }
}

async function inspectNpm(
  root: string,
  packageName: string,
  constraint: string,
): Promise<PackageFactWire> {
  const manifestPath = path.join(
    root,
    "node_modules",
    ...packageName.split("/"),
    "package.json",
  );
  try {
    const raw = JSON.parse(await readFile(manifestPath, "utf8")) as {
      version?: unknown;
    };
    const version = typeof raw.version === "string" ? raw.version : null;
    return {
      ecosystem: "npm",
      package: packageName,
      scope: "project",
      installed: version !== null,
      version,
      versionConstraint: constraint,
      satisfiesConstraint:
        version !== null ? satisfiesVersion(version, constraint) : false,
    };
  } catch {
    return {
      ecosystem: "npm",
      package: packageName,
      scope: "project",
      installed: false,
      versionConstraint: constraint,
      satisfiesConstraint: false,
    };
  }
}

async function inspectPackage(
  root: string,
  ecosystem: string,
  packageName: string,
  constraint: string,
): Promise<PackageFactWire> {
  if (ecosystem === "pypi")
    return await inspectPypi(root, packageName, constraint);
  if (ecosystem === "npm")
    return await inspectNpm(root, packageName, constraint);
  return {
    ecosystem,
    package: packageName,
    scope: "project",
    installed: false,
    versionConstraint: constraint,
    satisfiesConstraint: false,
  };
}

async function installProjectPackage(
  root: string,
  ecosystem: string,
  packageName: string,
  constraint: string,
): Promise<void> {
  const spec = `${packageName}${constraint === "*" ? "" : constraint}`;
  if (ecosystem === "pypi") {
    const uv = which("uv");
    if (uv !== null && (await exists(path.join(root, "pyproject.toml")))) {
      await exec(uv, ["add", spec], { cwd: root, maxBuffer: 64 * 1024 * 1024 });
      return;
    }
    const python = await projectPython(root);
    if (python === null)
      throw new Error("no Python executable is available for the project");
    await exec(python, ["-m", "pip", "install", spec], {
      cwd: root,
      maxBuffer: 64 * 1024 * 1024,
    });
    return;
  }
  if (ecosystem === "npm") {
    const manager = await projectPackageManager(root);
    const executable = which(manager);
    if (executable === null)
      throw new Error(`${manager} is not available for the project`);
    await exec(
      executable,
      [
        ...DEV_INSTALL_ARGS[manager],
        `${manager === "deno" ? "npm:" : ""}${packageName}@${constraint}`,
      ],
      {
        cwd: root,
        maxBuffer: 64 * 1024 * 1024,
      },
    );
    return;
  }
  if (ecosystem === "cargo") {
    const cargo = which("cargo");
    if (cargo === null) throw new Error("Cargo is not available");
    await exec(cargo, ["add", `${packageName}@${constraint}`], {
      cwd: root,
      maxBuffer: 64 * 1024 * 1024,
    });
    return;
  }
  throw new Error(`unsupported package ecosystem ${ecosystem}`);
}

async function ensurePypiProvider(
  cache: string,
  packageName: string,
  version: string,
  executableName: string,
): Promise<string> {
  const executable = executableInVenv(cache, executableName);
  if (await exists(executable)) return executable;
  await mkdir(path.dirname(cache), { recursive: true });
  const uv = which("uv");
  if (uv !== null) {
    await exec(uv, ["venv", cache], { maxBuffer: 64 * 1024 * 1024 });
    await exec(
      uv,
      [
        "pip",
        "install",
        "--python",
        pythonInVenv(cache),
        `${packageName}==${version}`,
      ],
      { maxBuffer: 64 * 1024 * 1024 },
    );
  } else {
    const python = which("python3") ?? which("python");
    if (python === null)
      throw new Error("Python is required to install this provider");
    await exec(python, ["-m", "venv", cache]);
    await exec(
      pythonInVenv(cache),
      ["-m", "pip", "install", `${packageName}==${version}`],
      {
        maxBuffer: 64 * 1024 * 1024,
      },
    );
  }
  if (!(await exists(executable))) {
    throw new Error(`provider installation did not expose ${executableName}`);
  }
  return executable;
}

async function ensureNpmProvider(
  cache: string,
  packageName: string,
  version: string,
  executableName: string,
): Promise<string> {
  const cached = await compatibleProjectNpmExecutable(
    cache,
    packageName,
    executableName,
    version,
  );
  if (cached !== null) return cached;
  await mkdir(cache, { recursive: true });
  if (process.versions.deno !== undefined) {
    await writeFile(
      path.join(cache, "package.json"),
      JSON.stringify({
        private: true,
        dependencies: { [packageName]: version },
      }),
    );
    await exec(
      process.execPath,
      ["install", "--node-modules-dir=auto", "--no-lock"],
      { cwd: cache, maxBuffer: 64 * 1024 * 1024 },
    );
  } else {
    const bun = which("bun");
    if (bun !== null) {
      await exec(bun, ["add", `${packageName}@${version}`], {
        cwd: cache,
        maxBuffer: 64 * 1024 * 1024,
      });
    } else {
      const npm = which("npm");
      if (npm === null)
        throw new Error(
          "neither Bun nor npm is available to install this provider",
        );
      await exec(npm, ["install", `${packageName}@${version}`], {
        cwd: cache,
        maxBuffer: 64 * 1024 * 1024,
      });
    }
  }
  const executable = await compatibleProjectNpmExecutable(
    cache,
    packageName,
    executableName,
    version,
  );
  if (executable === null)
    throw new Error(
      `provider installation did not expose compatible ${executableName}`,
    );
  return executable;
}

async function ensureCargoProvider(
  cache: string,
  packageName: string,
  version: string,
  executableName: string,
): Promise<string> {
  const executable =
    process.platform === "win32"
      ? path.join(cache, "bin", `${executableName}.exe`)
      : path.join(cache, "bin", executableName);
  if (await exists(executable)) return executable;
  const cargo = which("cargo");
  if (cargo === null)
    throw new Error("Cargo is required to install this provider");
  await mkdir(cache, { recursive: true });
  await exec(
    cargo,
    ["install", packageName, "--version", version, "--root", cache],
    {
      maxBuffer: 64 * 1024 * 1024,
    },
  );
  if (!(await exists(executable))) {
    throw new Error(`provider installation did not expose ${executableName}`);
  }
  return executable;
}

export class LocalEnvironmentExecutor {
  readonly root: string;
  readonly dryvHome: string;
  readonly capabilities: EnvironmentCapabilitiesWire;
  private readonly approveMutation:
    | ((reason: string) => Promise<boolean>)
    | undefined;

  constructor(options: LocalEnvironmentOptions) {
    this.root = path.resolve(options.root);
    this.dryvHome = path.resolve(
      options.dryvHome ?? path.join(os.homedir(), ".dryv"),
    );
    this.approveMutation = options.approveMutation;
    this.capabilities = {
      protocolVersion: ENVIRONMENT_PROTOCOL_VERSION,
      operations: [...LOCAL_ENVIRONMENT_OPERATIONS].sort(),
    };
  }

  async execute(
    requirement: EnvironmentRequirementWire,
  ): Promise<EnvironmentExecutionResult> {
    try {
      if (requirement.operation === "resource.read") {
        const absolute = path.resolve(this.root, requirement.path);
        const relative = path.relative(this.root, absolute);
        if (relative.startsWith("..") || path.isAbsolute(relative)) {
          throw new Error("requested resource is outside the workspace");
        }
        assertProjectResourceIncluded(
          this.root,
          path.relative(this.root, absolute).split(path.sep).join("/"),
        );
        const buffer = await readFile(absolute);
        const binary = buffer.includes(0);
        if (binary || requirement.expectedKind === "binary") {
          return {
            result: {
              operation: "resource.read",
              resource: {
                kind: "binary",
                path: requirement.path,
                content: buffer.toString("base64"),
                encoding: "base64",
              },
            },
          };
        }
        return {
          result: {
            operation: "resource.read",
            resource: {
              kind: "text",
              path: requirement.path,
              content: buffer.toString("utf8"),
            },
          },
        };
      }

      if (requirement.operation === "package.inspect") {
        if (requirement.scope !== "project") {
          throw new Error(
            "package.inspect currently supports project scope only",
          );
        }
        const fact = await inspectPackage(
          await packageDirectory(
            this.root,
            requirement.ecosystem,
            requirement.workspace,
          ),
          requirement.ecosystem,
          requirement.package,
          requirement.versionConstraint,
        );
        return { result: { operation: "package.inspect", fact } };
      }

      if (requirement.operation === "package.install") {
        if (requirement.scope !== "project") {
          throw new Error(
            "package.install currently supports project scope only",
          );
        }
        if (requirement.approvalRequired !== false) {
          if (this.approveMutation === undefined) {
            return {
              failure: {
                operation: requirement.operation,
                status: "denied",
                message: "package installation requires user approval",
              },
            };
          }
          const approved = await this.approveMutation(requirement.reason);
          if (!approved) {
            return {
              failure: {
                operation: requirement.operation,
                status: "denied",
                message: "user denied package installation",
              },
            };
          }
        }
        const directory = await packageDirectory(
          this.root,
          requirement.ecosystem,
          requirement.workspace,
        );
        await installProjectPackage(
          directory,
          requirement.ecosystem,
          requirement.package,
          requirement.versionConstraint,
        );
        const fact = await inspectPackage(
          directory,
          requirement.ecosystem,
          requirement.package,
          requirement.versionConstraint,
        );
        return { result: { operation: "package.install", fact } };
      }

      if (
        requirement.operation === "executable.resolve" ||
        requirement.operation === "executable.version"
      ) {
        const resolved = which(requirement.executable);
        let version: string | null = null;
        if (
          resolved !== null &&
          requirement.operation === "executable.version"
        ) {
          try {
            const { stdout, stderr } = await exec(resolved, ["--version"]);
            version = (stdout || stderr).trim().split(/\r?\n/, 1)[0] ?? null;
          } catch {
            version = null;
          }
        }
        const fact: ExecutableFactWire = {
          executable: requirement.executable,
          resolvedPath: resolved,
          version,
        };
        return { result: { operation: requirement.operation, fact } };
      }

      if (requirement.operation === "provider.ensure") {
        const cache = path.join(
          this.dryvHome,
          "providers",
          safeName(requirement.kind),
          safeName(requirement.implementation),
          safeName(requirement.version),
        );
        let executable =
          requirement.ecosystem === "npm"
            ? await compatibleProjectNpmExecutable(
                this.root,
                requirement.package,
                requirement.executable,
                requirement.version,
              )
            : requirement.ecosystem === "pypi"
              ? await compatibleProjectPypiExecutable(
                  this.root,
                  requirement.executable,
                  requirement.version,
                )
              : null;
        if (executable === null) {
          executable = await compatibleExecutableOnPath(
            requirement.executable,
            requirement.version,
          );
        }
        if (executable === null) {
          if (requirement.ecosystem === "pypi") {
            executable = await ensurePypiProvider(
              cache,
              requirement.package,
              requirement.version,
              requirement.executable,
            );
          } else if (requirement.ecosystem === "npm") {
            executable = await ensureNpmProvider(
              cache,
              requirement.package,
              requirement.version,
              requirement.executable,
            );
          } else if (requirement.ecosystem === "cargo") {
            executable = await ensureCargoProvider(
              cache,
              requirement.package,
              requirement.version,
              requirement.executable,
            );
          } else {
            throw new Error(
              `unsupported provider ecosystem ${requirement.ecosystem}`,
            );
          }
        }
        const authorCompatible =
          requirement.authorVersion !== null &&
          requirement.authorVersion !== undefined &&
          requirement.authorCompatibility !== null &&
          requirement.authorCompatibility !== undefined
            ? satisfiesVersion(
                requirement.authorVersion,
                requirement.authorCompatibility,
              )
            : null;
        const fact: ProviderFactWire = {
          kind: requirement.kind,
          implementation: requirement.implementation,
          version: requirement.version,
          executable,
          ready: true,
          authorVersion: requirement.authorVersion ?? null,
          authorCompatibility: requirement.authorCompatibility ?? null,
          authorCompatible,
        };
        return { result: { operation: "provider.ensure", fact } };
      }

      throw new Error("unreachable environment requirement");
    } catch (error: unknown) {
      return {
        failure: {
          operation: requirement.operation,
          status: "failed",
          message: error instanceof Error ? error.message : String(error),
        },
      };
    }
  }
}
