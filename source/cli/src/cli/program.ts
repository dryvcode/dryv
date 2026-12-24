import chalk from "chalk";
import { Command, Option } from "commander";
import { findGuide, GUIDES } from "#root/src/guides/guides.js";
import { writeProjectDocs } from "#root/src/guides/project-docs.js";
import { CLI_VERSION } from "#root/src/version.js";
import { checkpointCommand } from "#root/src/workspace/checkpoint-generation.js";
import { runBuild } from "./commands/build.ts";
import { runCheck } from "./commands/check.ts";
import {
  type ContextCommandOptions,
  runContextList,
  runContextShow,
} from "./commands/context.ts";
import { runDefaultCommand, runUi } from "./commands/default-command.ts";
import {
  type CleanCommandOptions,
  runClean,
  runDoctor,
} from "./commands/doctor-clean.ts";
import { runGenerate } from "./commands/generate.ts";
import { runInfo } from "./commands/info.ts";
import { runConfigure, runInit } from "./commands/init-configure.ts";
import {
  runActionAdd,
  runActionList,
  runPackAdd,
  runPackInfo,
  runPackRemove,
  runPackSearch,
  runPackUpdate,
  runPackValidate,
} from "./commands/pack.ts";
import {
  runApply,
  runPlan,
  runUndo,
  runValidate,
} from "./commands/plan-apply.ts";
import { runPreview } from "./commands/preview.ts";
import {
  runServerDoctor,
  runServerInfo,
  runServerInspect,
  runServerPlugins,
  runServerSetup,
  runServerValidate,
} from "./commands/server.ts";
import {
  type BuildCommandOptions,
  type CheckCommandOptions,
  type CommonCommandOptions,
  type ConfigureCommandOptions,
  collect,
  commonOptions,
  type DefaultCommandOptions,
  type DoctorCommandOptions,
  type GenerateCommandOptions,
  type InfoCommandOptions,
  type InitCommandOptions,
  type LocalStateCommandOptions,
  optionsWithResolvedApi,
  type PackCommandOptions,
  parseAuthor,
  parseCacheMode,
  parseDefaultAction,
  parseDiffMode,
  parseRuntimeIrFormat,
  resolvedCommandOptions,
  type ServerDoctorCommandOptions,
  type ServerInfoCommandOptions,
  type ServerManifestCommandOptions,
  type ServerSetupCommandOptions,
  type StatusCommandOptions,
  setActiveApiExplicit,
  type TrustCommandOptions,
  type UiCommandOptions,
  type WatchCommandOptions,
  type WhyCommandOptions,
} from "./commands/shared.ts";
import {
  runExplainChange,
  runStatus,
  runWhy,
} from "./commands/status-explain.ts";
import {
  runTrustGrant,
  runTrustRevoke,
  runTrustStatus,
} from "./commands/trust.ts";
import { runWatch } from "./commands/watch.ts";
import { getDefaultApiUrl } from "./defaults.ts";
import { registerDeveloperArtifactCommands } from "./developer-artifacts.ts";
import { printMachineResult } from "./machine.ts";
import { isInteractive, logo } from "./style.ts";

export function createProgram(): Command {
  const program = new Command();
  program.hook("preAction", (_command, action) => {
    let explicitApi: string | undefined;
    for (
      let current: Command | null = action;
      current !== null;
      current = current.parent
    ) {
      if (current.getOptionValueSource("api") === "cli") {
        explicitApi = current.getOptionValue("api") as string;
        break;
      }
    }
    const apiExplicit = setActiveApiExplicit(
      explicitApi !== undefined || process.env.DRYV_API_URL !== undefined,
    );
    action.setOptionValue("apiExplicit", apiExplicit);
    if (explicitApi !== undefined) action.setOptionValue("api", explicitApi);
    // A flag given before the subcommand (`dryv -y pack init`) or consumed by the program
    // (`dryv pack init --yes`) must still reach a subcommand that declares the same option.
    for (const name of ["yes", "json", "quiet", "input", "root"] as const) {
      if (
        program.getOptionValueSource(name) === "cli" &&
        action.options.some((option) => option.attributeName() === name)
      ) {
        action.setOptionValue(name, program.getOptionValue(name));
      }
    }
  });
  program
    .name("dryv")
    .description(
      "Dryv client — author, inspect, generate, diff, and apply project output",
    )
    .version(
      isInteractive()
        ? logo(`dryv ${CLI_VERSION}`, "declare once, generate everything")
        : CLI_VERSION,
    )
    .option("--plain", "no animation, links, logo or prompts", false)
    .showHelpAfterError()
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "-y, --yes",
      "approve requested environment changes without prompting",
      false,
    )
    .option("--json", "print one JSON result document to stdout", false)
    .option("-q, --quiet", "only print errors and final result", false)
    .option("--no-input", "do not prompt; fail clearly when input is required")
    .action(async (options: DefaultCommandOptions) =>
      runDefaultCommand(program, options),
    );

  program
    .command("ui")
    .description("open the full-screen Dryv project interface")
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .action(async (options: UiCommandOptions, command: Command) =>
      runUi(resolvedCommandOptions(options, command)),
    );

  program
    .command("info")
    .description(
      "show Dryv API, client-session, engine, and Template Server capabilities",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option(
      "--root <path>",
      "project root for dryv.server.yaml resolution",
      process.cwd(),
    )
    .option("--json", "print one JSON result document to stdout", false)
    .option(
      "--no-input",
      "accepted for automation parity; info never prompts",
      false,
    )
    .action(async (options: InfoCommandOptions, command: Command) =>
      runInfo(resolvedCommandOptions(options, command)),
    );

  const context = program
    .command("context")
    .description(
      "discover the template context vocabulary served by the engine",
    );
  context
    .command("list")
    .description("list context roots and types")
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--json", "print the catalog as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; context inspection never prompts",
      false,
    )
    .action(async (options: ContextCommandOptions, command: Command) =>
      runContextList(resolvedCommandOptions(options, command)),
    );
  context
    .command("show <path>")
    .description(
      "show what one context path reads, e.g. schema.fields[].value.is.boolean",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--json", "print the result as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; context inspection never prompts",
      false,
    )
    .action(
      async (path: string, options: ContextCommandOptions, command: Command) =>
        runContextShow(path, resolvedCommandOptions(options, command)),
    );

  program
    .command("watch")
    .description(
      "watch shared project activity produced by any connected Dryv client",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--system",
      "also watch API and Template Server system activity",
      false,
    )
    .option(
      "--from-now",
      "do not replay buffered activity when subscribing",
      false,
    )
    .action(async (options: WatchCommandOptions, command: Command) =>
      runWatch(resolvedCommandOptions(options, command)),
    );

  program
    .command("build")
    .description(
      "resolve authoring requirements and compile authored source into canonical Runtime IR",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--yes",
      "approve requested environment changes without prompting",
      false,
    )
    .option("--json", "print one JSON result document to stdout", false)
    .option(
      "--ir-out <path>",
      "override Runtime IR output directory for this invocation",
    )
    .option(
      "--ir-name <name>",
      "override Runtime IR output base filename for this invocation",
    )
    .option(
      "--ir-format <format>",
      "Runtime IR format to write; repeat for multiple formats",
      collect,
      [] as string[],
    )
    .option(
      "--no-input",
      "do not prompt; fail rather than request environment mutation approval",
    )
    .action(async (options: BuildCommandOptions, command: Command) => {
      const resolved = resolvedCommandOptions(options, command);
      await runBuild({
        ...resolved,
        irFormat: resolved.irFormat.map(parseRuntimeIrFormat),
      });
    });

  program
    .command("init")
    .description("create an explicit dryv.yaml usage document for this project")
    .option("--root <path>", "project root", process.cwd())
    .addOption(
      new Option(
        "--author <author>",
        "authoring source: ir, typescript, or python",
      )
        .default("ir")
        .argParser(parseAuthor),
    )
    .option(
      "--author-path <path>",
      "IR file path or authored entrypoint path (defaults inside workspace.path)",
    )
    .option(
      "--pack <key=path>",
      "pack activation to add; repeatable",
      collect,
      [] as string[],
    )
    .option("--workspace-path <path>", "Dryv working folder", "dryv")
    .option(
      "--pack-source-path <path>",
      "local pack source directory (defaults inside workspace.path)",
    )
    .option(
      "--destination <path>",
      "base generated-code destination",
      "generated",
    )
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("--no-docs", "do not seed documentation and agent resources")
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned init result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: InitCommandOptions, command: Command) =>
      runInit(resolvedCommandOptions(options, command)),
    );

  program
    .command("docs")
    .description("show built-in guides, or write them into this project")
    .argument("[topic]", "guide topic; omit to list topics")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--write",
      "refresh working-folder documentation and root agent pointer",
      false,
    )
    .option("--json", "print the result as JSON", false)
    .action(
      async (
        topic: string | undefined,
        options: { root: string; write: boolean; json: boolean },
      ) => {
        if (options.write) {
          const result = await writeProjectDocs(options.root);
          if (options.json)
            printMachineResult("docs", "applied", { ...result });
          else
            for (const file of result.written)
              console.log(chalk.green(`✓ Wrote ${file}`));
          return;
        }
        if (topic === undefined) {
          if (options.json) {
            printMachineResult("docs", "ok", {
              topics: GUIDES.map((g) => ({ topic: g.topic, title: g.title })),
            });
            return;
          }
          console.log(chalk.bold("Dryv guides (dryv docs <topic>)"));
          for (const g of GUIDES)
            console.log(`  ${g.topic.padEnd(10)} ${g.title}`);
          return;
        }
        const guide = findGuide(topic);
        if (guide === undefined) {
          const known = GUIDES.map((g) => g.topic).join(", ");
          if (options.json)
            printMachineResult("docs", "not-found", { topic, known });
          else
            console.error(chalk.red(`Unknown topic "${topic}". Try: ${known}`));
          process.exitCode = 3;
          return;
        }
        if (options.json) printMachineResult("docs", "ok", { ...guide });
        else console.log(guide.body);
      },
    );

  program
    .command("configure")
    .description("preview and write structured dryv.yaml configuration edits")
    .option("--root <path>", "project root", process.cwd())
    .addOption(
      new Option(
        "--default-action <action>",
        "build default action: plan or generate",
      ).argParser(parseDefaultAction),
    )
    .addOption(
      new Option(
        "--cache <mode>",
        "build cache mode: reuse, refresh, or disabled",
      ).argParser(parseCacheMode),
    )
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned configure result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: ConfigureCommandOptions) => runConfigure(options));

  const action = program
    .command("action")
    .description(
      "add ready-made generation actions, such as removing unused imports",
    );
  action
    .command("list")
    .description("list the available action presets")
    .option("--json", "print as JSON", false)
    .action((options: { json: boolean }) => runActionList(options));
  action
    .command("add <preset>")
    .description(
      "add a preset to dryv.yaml and attach it to your code destinations",
    )
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--destination <key>",
      "destination to attach it to; repeatable (default: all code destinations)",
      collect,
      [] as string[],
    )
    .option("--name <id>", "action id in dryv.yaml (default: the preset id)")
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option("--no-input", "do not prompt", false)
    .action(
      async (
        preset: string,
        options: PackCommandOptions & { destination: string[]; name?: string },
      ) => runActionAdd(preset, options),
    );

  const pack = program
    .command("pack")
    .description("develop, discover and manage Dryv packs");
  pack
    .command("search [query]")
    .description("search the official pack catalog projection")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print catalog entries as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (query: string | undefined, options: PackCommandOptions) =>
      runPackSearch(query, options),
    );
  pack
    .command("list")
    .description("list all official packs")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print catalog entries as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (options: PackCommandOptions) => runPackSearch("", options));
  pack
    .command("info <id>")
    .description("show one catalog pack")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print pack info as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (id: string, options: PackCommandOptions) =>
      runPackInfo(id, options),
    );
  pack
    .command("add <id>")
    .description("add a catalog pack as an explicit dryv.yaml activation")
    .option(
      "--ref <ref>",
      "commit or tag to pin a new pack source (required when dryv.yaml has none)",
    )
    .option("--root <path>", "project root", process.cwd())
    .option("--activation <key>", "project activation key")
    .option("--destination <path>", "generated-code destination path")
    .option("--source-name <key>", "pack source key in dryv.yaml", "official")
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (id: string, options: PackCommandOptions) =>
      runPackAdd(id, options),
    );
  pack
    .command("remove <activation>")
    .description("remove a pack activation from dryv.yaml")
    .option("--root <path>", "project root", process.cwd())
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (activation: string, options: PackCommandOptions) =>
      runPackRemove(activation, options),
    );
  pack
    .command("update")
    .description("update an explicit pack source ref in dryv.yaml")
    .option("--root <path>", "project root", process.cwd())
    .option("--source-name <key>", "pack source key in dryv.yaml", "official")
    .option("--ref <ref>", "new source ref", "develop")
    .option("--dry-run", "preview dryv.yaml without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned edit as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: PackCommandOptions) => runPackUpdate(options));
  const packCatalog = pack
    .command("catalog")
    .description("inspect the official pack catalog projection");
  packCatalog
    .command("validate")
    .description("validate the local official catalog projection")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print validation result as JSON", false)
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--no-input", "do not prompt", false)
    .option(
      "--dry-run",
      "accepted for option consistency; has no effect",
      false,
    )
    .action(async (options: PackCommandOptions) => runPackValidate(options));

  registerDeveloperArtifactCommands(program, pack);

  program
    .command("doctor")
    .description(
      "inspect Dryv project, API, pack catalog and execution readiness",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print the doctor report as JSON", false)
    .option("--no-input", "do not prompt; doctor is observation-only")
    .action(async (options: DoctorCommandOptions, command: Command) =>
      runDoctor(resolvedCommandOptions(options, command)),
    );

  program
    .command("clean")
    .description(
      "remove Dryv plans, journals, logs and caches stored outside the project",
    )
    .option("--root <path>", "project root", process.cwd())
    .option("--global", "clean every project and the shared cache", false)
    .option(
      "--all",
      "remove everything for the scope, ignoring retention",
      false,
    )
    .option("--dry-run", "show what would be removed", false)
    .option("--json", "print the clean report as JSON", false)
    .option("--no-input", "do not prompt; clean never prompts")
    .action(async (options: CleanCommandOptions, command: Command) =>
      runClean(resolvedCommandOptions(options, command)),
    );

  commonOptions(
    program
      .command("check [path]")
      .description("detect and validate a Dryv artifact by explicit filename")
      .addOption(
        new Option(
          "--artifact <kind>",
          "artifact kind: project, pack, or server",
        ).choices(["project", "pack", "server"]),
      ),
  ).action(
    async (
      target: string | undefined,
      options: CheckCommandOptions,
      command: Command,
    ) => {
      const resolved = resolvedCommandOptions(options, command);
      await runCheck(target, await optionsWithResolvedApi(resolved));
    },
  );

  const server = program
    .command("server")
    .description(
      "inspect and configure explicit Dryv API/Template Server wiring",
    );
  server
    .command("info")
    .description("show connected API, Engine and Template Server information")
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print server information as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; server info never prompts",
      false,
    )
    .action(async (options: ServerInfoCommandOptions, command: Command) =>
      runServerInfo(resolvedCommandOptions(options, command)),
    );
  server
    .command("plugins")
    .description(
      "list live Template Server/plugin connections exposed by the API",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print Template Server information as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; plugin inspection never prompts",
      false,
    )
    .action(async (options: ServerInfoCommandOptions, command: Command) =>
      runServerPlugins(resolvedCommandOptions(options, command)),
    );
  server
    .command("setup")
    .description("configure servers in dryv.yaml; does not deploy servers")
    .option("--root <path>", "workspace root for the manifest", process.cwd())
    .option("--output <path>", "project configuration filename", "dryv.yaml")
    .option("--name <name>", "API server manifest name", "local")
    .option("--url <url>", "Dryv API endpoint", getDefaultApiUrl())
    .option(
      "--template <name=url>",
      "Template Server endpoint; repeatable",
      collect,
      [] as string[],
    )
    .option("--dry-run", "preview the server manifest without writing", false)
    .option("-y, --yes", "write without prompting", false)
    .option("--json", "print the planned server manifest as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when approval is required",
    )
    .action(async (options: ServerSetupCommandOptions) =>
      runServerSetup(options),
    );
  server
    .command("inspect")
    .description("inspect servers in dryv.yaml without connecting")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print server manifest facts as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; server inspect never prompts",
      false,
    )
    .action(async (options: ServerManifestCommandOptions) =>
      runServerInspect(options),
    );
  server
    .command("validate")
    .description("validate dryv.server.yaml wiring without connecting")
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print validation result as JSON", false)
    .option(
      "--no-input",
      "accepted for automation parity; server validate never prompts",
      false,
    )
    .action(async (options: ServerManifestCommandOptions) =>
      runServerValidate(options),
    );
  server
    .command("doctor")
    .description(
      "validate dryv.server.yaml and check configured API and Template Servers",
    )
    .option("--api <url>", "Dryv API base URL", getDefaultApiUrl())
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--launch",
      "launch unreachable manifest-declared local Template Server commands for this check",
      false,
    )
    .option("--json", "print server doctor result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail if --launch requires ungranted workspace trust",
    )
    .action(async (options: ServerDoctorCommandOptions, command: Command) =>
      runServerDoctor(resolvedCommandOptions(options, command)),
    );

  const trust = program
    .command("trust")
    .description("manage local trust for project-controlled Dryv execution")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "--from <path>",
      "inherit a trusted checkout's grant and checkpoints; inputs must match",
    )
    .option("-y, --yes", "grant trust without prompting", false)
    .option("--json", "print trust result as JSON", false)
    .option(
      "--no-input",
      "do not prompt; fail clearly when trust cannot be granted",
    )
    .action(async (options: TrustCommandOptions, command: Command) =>
      runTrustGrant(resolvedCommandOptions(options, command)),
    );
  trust
    .command("status")
    .description("show whether this workspace is locally trusted")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--json", "print trust status as JSON", false)
    .option("--no-input", "do not prompt", false)
    .action(async (options: TrustCommandOptions, command: Command) =>
      runTrustStatus(resolvedCommandOptions(options, command)),
    );
  trust
    .command("revoke")
    .description("remove local trust for this workspace")
    .option("--root <path>", "project root", process.cwd())
    .option(
      "-y, --yes",
      "accepted for option consistency; has no effect",
      false,
    )
    .option("--json", "print trust status as JSON", false)
    .option("--no-input", "do not prompt", false)
    .action(async (options: TrustCommandOptions, command: Command) =>
      runTrustRevoke(resolvedCommandOptions(options, command)),
    );

  const checkpoint = program
    .command("checkpoint")
    .description("explicitly approve or inspect durable generation baselines");
  for (const action of ["approve", "status"] as const) {
    checkpoint
      .command(action)
      .option("--root <path>", "project root", process.cwd())
      .option(
        "--app <name>",
        "application activation to approve",
        collect,
        [] as string[],
      )
      .option("--store <name>", "store to approve", collect, [] as string[])
      .option("--json", "print one JSON result", false)
      .action(async (_options: object, command: Command) => {
        const options = command.optsWithGlobals() as {
          root: string;
          app: string[];
          store: string[];
          json: boolean;
        };
        if (options.app.length && options.store.length)
          throw new Error("approve one app or store scope at a time");
        const result = await checkpointCommand(options.root, action, {
          apps: options.app,
          stores: options.store,
        });
        if (options.json)
          printMachineResult(`checkpoint.${action}`, "ok", result);
        else console.log(JSON.stringify(result, null, 2));
      });
  }

  commonOptions(
    program
      .command("validate")
      .description("prepare and validate the current Dryv project"),
  ).action(async (options: CommonCommandOptions, command: Command) =>
    runValidate(resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("plan")
      .option(
        "--coverage",
        "inspect execution owners and verification obligations without rendering",
      )
      .description("prepare and show planned artifacts without writing files"),
  ).action(async (options: CommonCommandOptions, command: Command) =>
    runPlan({
      ...resolvedCommandOptions(options, command),
      coverage: command.opts().coverage === true,
    }),
  );

  commonOptions(
    program
      .command("apply <plan-id>")
      .description(
        "apply a previously saved rendered generation plan without re-rendering",
      ),
  ).action(
    async (planId: string, options: CommonCommandOptions, command: Command) =>
      runApply(planId, resolvedCommandOptions(options, command)),
  );

  program
    .command("undo")
    .option(
      "--interrupted",
      "recover the last incomplete managed file apply",
      false,
    )
    .description(
      "undo the most recent generated file apply when its journal is still valid",
    )
    .option("--root <path>", "project root", process.cwd())
    .option("--json", "print one JSON result document to stdout", false)
    .option(
      "--no-input",
      "accepted for automation parity; undo never prompts",
      false,
    )
    .action(async (options: LocalStateCommandOptions) => runUndo(options));

  commonOptions(
    program
      .command("status")
      .description("show generated output drift and freshness"),
  ).action(async (options: StatusCommandOptions, command: Command) =>
    runStatus(resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("why <path>")
      .description("explain one generated path from persisted evidence")
      .option("-v, --verbose", "show every detail", false),
  ).action(async (path: string, options: WhyCommandOptions, command: Command) =>
    runWhy(path, resolvedCommandOptions(options, command)),
  );

  const explain = program
    .command("explain")
    .description("explain generation evidence");
  commonOptions(
    explain
      .command("change [run-id]")
      .description("explain current or historical generated changes")
      .addOption(
        new Option(
          "--baseline <name>",
          "compare with an explicitly approved checkpoint",
        ).choices(["approved"]),
      )
      .option("--check", "exit 2 when approved changes are detected", false)
      .addOption(
        new Option("--diff <mode>", "diff output mode")
          .default("stat")
          .argParser(parseDiffMode),
      ),
  ).action(
    async (
      runId: string | undefined,
      options: StatusCommandOptions,
      command: Command,
    ) => runExplainChange(runId, resolvedCommandOptions(options, command)),
  );

  commonOptions(
    program
      .command("diff")
      .description("show what generate would change, as full diffs"),
  ).action(async (options: GenerateCommandOptions, command: Command) =>
    runGenerate({
      ...resolvedCommandOptions(options, command),
      dryRun: true,
      check: false,
      actions: true,
      quiet: false,
      verbose: false,
      color: true,
      diff: "full",
    }),
  );

  program
    .command("preview <file>")
    .description("print a project file with syntax highlighting")
    .option("--root <path>", "project root", process.cwd())
    .option("--full", "print every line", false)
    .action(async (file: string, options: object, command: Command) =>
      runPreview(
        file,
        command.optsWithGlobals() as { root: string; full: boolean },
      ),
    );

  commonOptions(
    program
      .command("generate")
      .description(
        "prepare, generate, preview diffs, and optionally apply output",
      ),
  )
    .option(
      "-n, --dry-run",
      "show generated diffs but never write files",
      false,
    )
    .option(
      "--check",
      "do not write; exit with status 2 when generated output differs",
      false,
    )
    .option(
      "--starter <path>",
      "create one absent project-owned file from its current proposal",
    )
    .option("--no-actions", "skip resolved file and final actions")
    .addOption(
      new Option("--diff <mode>", "diff output mode: stat, names, or full")
        .default("stat")
        .argParser(parseDiffMode),
    )
    .option("-q, --quiet", "only print errors and final result", false)
    .option("-v, --verbose", "show additional generation details", false)
    .option("--no-color", "disable ANSI color")
    .action(async (options: GenerateCommandOptions, command: Command) =>
      runGenerate(resolvedCommandOptions(options, command)),
    );

  return program;
}
