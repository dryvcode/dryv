import {
  type ClientExecutionCapabilities,
  detectClientExecutionCapabilities,
} from "#root/src/capabilities/client.js";
import type {
  GitPackSource,
  LocalPackSource,
  PackagePackSource,
  PackResolveRequest,
  ResolvedPackResource,
} from "./contracts.ts";
import type { ResourceLimits } from "./files.ts";
import { type GitPackResolverOptions, resolveGitPack } from "./git.ts";
import { resolveLocalPack } from "./local.ts";

export class ClientCapabilityUnavailableError extends Error {
  readonly capability: string;

  constructor(capability: string, message: string) {
    super(message);
    this.name = "ClientCapabilityUnavailableError";
    this.capability = capability;
  }
}

export interface PackResourceResolverOptions {
  readonly limits?: ResourceLimits;
  readonly git?: Omit<GitPackResolverOptions, "limits">;
}

export class PackResourceResolver {
  readonly projectRoot: string;
  readonly options: PackResourceResolverOptions;

  constructor(projectRoot: string, options: PackResourceResolverOptions = {}) {
    this.projectRoot = projectRoot;
    this.options = options;
  }

  async capabilities(): Promise<ClientExecutionCapabilities> {
    return await detectClientExecutionCapabilities(this.projectRoot);
  }

  async resolve(request: PackResolveRequest): Promise<ResolvedPackResource> {
    const capabilities = await this.capabilities();

    if (request.source.type === "local") {
      if (!capabilities.packs.local) {
        throw new ClientCapabilityUnavailableError(
          "pack.local",
          "this environment cannot read local pack resources",
        );
      }
      return await resolveLocalPack(
        this.projectRoot,
        request as PackResolveRequest & { readonly source: LocalPackSource },
        this.options.limits,
      );
    }

    if (request.source.type === "git") {
      if (!capabilities.packs.gitNative) {
        throw new ClientCapabilityUnavailableError(
          "pack.git.native",
          "this environment does not provide native Git pack resolution",
        );
      }
      const gitOptions: GitPackResolverOptions =
        this.options.limits === undefined
          ? { ...this.options.git }
          : { ...this.options.git, limits: this.options.limits };
      return await resolveGitPack(
        this.projectRoot,
        request as PackResolveRequest & { readonly source: GitPackSource },
        gitOptions,
      );
    }

    throw new ClientCapabilityUnavailableError(
      "pack.package",
      "package pack sources need the Dryv Platform registry, which this starter CLI does not use; use a local path or a Git source",
    );
  }
}
