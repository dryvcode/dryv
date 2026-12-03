import { constants } from "node:fs";
import { access, realpath } from "node:fs/promises";
import { spawnProcess, which } from "#root/src/platform/process.js";

export class WorkspaceCapabilities {
  readonly read: boolean;
  readonly write: boolean;
  readonly virtual: boolean;

  constructor(read: boolean, write: boolean, virtual = false) {
    this.read = read;
    this.write = write;
    this.virtual = virtual;
    Object.freeze(this);
  }
}

export class PackResolverCapabilities {
  readonly local: boolean;
  readonly gitNative: boolean;
  readonly githubProvider: boolean;
  readonly package: boolean;

  constructor(
    local: boolean,
    gitNative: boolean,
    githubProvider: boolean,
    packageResolver: boolean,
  ) {
    this.local = local;
    this.gitNative = gitNative;
    this.githubProvider = githubProvider;
    this.package = packageResolver;
    Object.freeze(this);
  }
}

export class AuthoringCapabilities {
  readonly backends: readonly string[];

  constructor(backends: readonly string[] = []) {
    const normalized = [...backends].sort();
    if (normalized.some((backend) => !backend.trim())) {
      throw new TypeError(
        "authoring backend capability names must not be empty",
      );
    }
    if (new Set(normalized).size !== normalized.length) {
      throw new TypeError(
        "authoring backend capabilities must not contain duplicates",
      );
    }
    this.backends = Object.freeze(normalized);
    Object.freeze(this);
  }
}

export class ClientExecutionCapabilities {
  readonly workspace: WorkspaceCapabilities;
  readonly packs: PackResolverCapabilities;
  readonly authoring: AuthoringCapabilities;

  constructor(
    workspace: WorkspaceCapabilities,
    packs: PackResolverCapabilities,
    authoring: AuthoringCapabilities = new AuthoringCapabilities(),
  ) {
    this.workspace = workspace;
    this.packs = packs;
    this.authoring = authoring;
    Object.freeze(this);
  }
}

export class ClientTransportCapabilities {
  readonly resourceBundleZip: boolean;
  readonly artifactBundleZip: boolean;
  readonly websocket: boolean;
  readonly streaming: boolean;

  constructor(
    resourceBundleZip: boolean,
    artifactBundleZip: boolean,
    websocket: boolean,
    streaming: boolean,
  ) {
    this.resourceBundleZip = resourceBundleZip;
    this.artifactBundleZip = artifactBundleZip;
    this.websocket = websocket;
    this.streaming = streaming;
    Object.freeze(this);
  }
}

export class ClientCapabilities {
  readonly version = "dryv.client/v1alpha1" as const;
  readonly transport: ClientTransportCapabilities;
  readonly execution: ClientExecutionCapabilities;

  constructor(
    transport: ClientTransportCapabilities,
    execution: ClientExecutionCapabilities,
  ) {
    this.transport = transport;
    this.execution = execution;
    Object.freeze(this);
  }
}

async function canAccess(path: string, mode: number): Promise<boolean> {
  try {
    await access(path, mode);
    return true;
  } catch {
    return false;
  }
}

async function commandAvailable(
  command: string,
  args: readonly string[],
  cwd: string,
): Promise<boolean> {
  try {
    const executable = which(command, { cwd });
    if (executable === null) return false;
    const process = spawnProcess([executable, ...args], {
      cwd,
      stdin: "ignore",
      stdout: "ignore",
      stderr: "ignore",
    });
    return (await process.exited) === 0;
  } catch {
    return false;
  }
}

export async function detectClientExecutionCapabilities(
  rootInput: string,
): Promise<ClientExecutionCapabilities> {
  const root = await realpath(rootInput);
  const readable = await canAccess(root, constants.R_OK);
  const writable = await canAccess(root, constants.W_OK);
  const gitNative =
    readable && (await commandAvailable("git", ["--version"], root));

  return new ClientExecutionCapabilities(
    new WorkspaceCapabilities(readable, writable, false),
    new PackResolverCapabilities(readable, gitNative, false, false),
  );
}

export async function detectClientCapabilities(
  rootInput: string,
): Promise<ClientCapabilities> {
  return new ClientCapabilities(
    new ClientTransportCapabilities(true, false, true, true),
    await detectClientExecutionCapabilities(rootInput),
  );
}
