#!/usr/bin/env bun
import { resolve } from "node:path";
import { spawn } from "bun";

const root = resolve(import.meta.dir, "../../..");
type Action =
  | "build"
  | "check"
  | "check:media"
  | "dev"
  | "docs:validate"
  | "format"
  | "format:check"
  | "lint"
  | "smoke"
  | "test"
  | "typecheck";
type Command = { cwd: string; args: string[] };
type Component = { actions: Partial<Record<Action, Command>>; label: string };

const workspace = (packageName: string, script: string): Command => ({
  cwd: root,
  args: ["bun", "run", "--filter", packageName, script],
});

const biome = (
  directory: string,
  action: "lint" | "format" | "format:check",
): Command => ({
  cwd: root,
  args: [
    "bunx",
    "--bun",
    "@biomejs/biome",
    ...(action === "lint"
      ? ["lint"]
      : ["format", action === "format" ? "--write" : "--check"]),
    directory,
  ],
});

const python = (project: string, args: string[]): Command => ({
  cwd: resolve(root, project),
  args: ["uv", "run", "--project", ".", ...args],
});

const pythonPackage = (
  label: string,
  project: string,
  options: { dev?: string | string[]; build?: boolean } = {},
): Component => {
  const actions: Partial<Record<Action, Command>> = {
    lint: python(project, ["ruff", "check", "."]),
    typecheck: {
      cwd: root,
      args: ["bun", "source/sdk/checks/python-types.ts", "--project", project],
    },
    test: python(project, ["pytest", "-q"]),
    format: python(project, ["ruff", "format", "."]),
    "format:check": python(project, ["ruff", "format", "--check", "."]),
  };
  if (options.dev)
    actions.dev = python(
      project,
      Array.isArray(options.dev) ? options.dev : options.dev.split(" "),
    );
  if (options.build)
    actions.build = { cwd: resolve(root, project), args: ["uv", "build"] };
  return { label, actions };
};

const typescriptPackage = (
  label: string,
  packageName: string,
  directory: string,
  options: {
    dev?: string;
    scripts?: Partial<Record<Action, string>>;
    available?: Action[];
    biomeActions?: ("lint" | "format" | "format:check")[];
  } = {},
): Component => {
  const actions: Partial<Record<Action, Command>> = {};
  for (const action of options.available ?? ["build", "test", "typecheck"]) {
    const script = options.scripts?.[action] ?? action;
    actions[action] = workspace(packageName, script);
  }
  for (const [action, script] of Object.entries(options.scripts ?? {}))
    actions[action as Action] = workspace(packageName, script);
  if (options.dev) actions.dev = workspace(packageName, options.dev);
  for (const action of options.biomeActions ?? [
    "lint",
    "format",
    "format:check",
  ])
    actions[action] = biome(directory, action);
  return { label, actions };
};

const components: Record<string, Component> = {
  cli: typescriptPackage("Starter CLI", "@dryvcode/starter-cli", "source/cli", {
    available: ["build", "check", "test", "typecheck"],
  }),
  engine: pythonPackage("Python engine", "source/engine/python/engine", {
    build: true,
  }),
  api: pythonPackage("Python API", "source/engine/python/api", {
    dev: [
      "dryv-api",
      "serve",
      "--host",
      "127.0.0.1",
      "--port",
      "8750",
      "--template-server",
      "dryv.server.yaml",
    ],
    build: true,
  }),
  "author:python": pythonPackage(
    "Python author",
    "source/plugins/authoring/python/author",
    { build: true },
  ),
  "author:typescript": typescriptPackage(
    "TypeScript author",
    "@dryvcode/author",
    "source/plugins/authoring/typescript/author",
    { available: ["build", "check", "test", "typecheck", "smoke"] },
  ),
  "compiler:python": pythonPackage(
    "Python compiler",
    "source/plugins/authoring/python/compiler",
    { build: true },
  ),
  "compiler:typescript": typescriptPackage(
    "TypeScript compiler",
    "@dryvcode/compiler",
    "source/plugins/authoring/typescript/compiler",
    { available: ["build", "check", "test", "typecheck", "smoke"] },
  ),
  jinja: pythonPackage(
    "Jinja template server",
    "source/plugins/templating/jinja",
    {
      dev: "dryv-jinja serve --host 127.0.0.1 --port 8765",
      build: true,
    },
  ),
  handlebars: typescriptPackage(
    "Handlebars template server",
    "@dryvcode/handlebars",
    "source/plugins/templating/handlebars",
    { dev: "start", available: ["build", "check", "test", "typecheck"] },
  ),
  liquid: typescriptPackage(
    "Liquid template server",
    "@dryvcode/liquid",
    "source/plugins/templating/liquid",
    { dev: "start", available: ["build", "check", "test", "typecheck"] },
  ),
  mustache: typescriptPackage(
    "Mustache template server",
    "@dryvcode/mustache",
    "source/plugins/templating/mustache",
    { dev: "start", available: ["build", "check", "test", "typecheck"] },
  ),
};

function printHelp(): void {
  console.log("Usage: bun run source <component> <action> [-- <arguments...>]");
  console.log("\nComponents and available actions:");
  for (const [name, component] of Object.entries(components)) {
    const actions = Object.keys(component.actions).join(", ");
    console.log(`  ${name.padEnd(22)} ${actions}`);
  }
}

export function resolveSourceCommand(argv: string[]): Command | "help" {
  const args = argv[0] === "--" ? argv.slice(1) : argv;
  if (args.length === 0 || args[0] === "--help" || args[0] === "help")
    return "help";

  const [first, second] = args;
  const nested = first === "author" || first === "compiler";
  const componentName = nested ? `${first}:${second}` : first;
  const actionIndex = nested ? 2 : 1;
  const action = args[actionIndex];
  const rest = args.slice(actionIndex + 1);
  const forwarded = rest[0] === "--" ? rest.slice(1) : rest;
  const component = components[componentName ?? ""];
  const command = component?.actions[action as Action];

  if (!component || !command || !action) {
    printHelp();
    throw new Error(`Unknown or unsupported source command: ${args.join(" ")}`);
  }
  return { cwd: command.cwd, args: [...command.args, ...forwarded] };
}

export async function main(argv = process.argv.slice(2)): Promise<number> {
  try {
    const command = resolveSourceCommand(argv);
    if (command === "help") {
      printHelp();
      return 0;
    }
    const child = spawn(command.args, {
      cwd: command.cwd,
      stdin: "inherit",
      stdout: "inherit",
      stderr: "inherit",
      env: process.env,
    });
    return await child.exited;
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    return 2;
  }
}

if (import.meta.main) process.exit(await main());
