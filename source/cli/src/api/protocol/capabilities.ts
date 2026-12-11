import { ClientCapabilities } from "#root/src/capabilities/client.js";

interface ClientCapabilitiesWire {
  readonly version: string;
  readonly transport: {
    readonly resourceBundleZip: boolean;
    readonly artifactBundleZip: boolean;
    readonly websocket: boolean;
    readonly streaming: boolean;
  };
  readonly execution: {
    readonly workspace: {
      readonly read: boolean;
      readonly write: boolean;
      readonly virtual: boolean;
    };
    readonly packs: {
      readonly local: boolean;
      readonly gitNative: boolean;
      readonly package: boolean;
      readonly githubProvider: boolean;
    };
    readonly authoring: {
      readonly backends: readonly string[];
    };
  };
}

function toWire(capabilities: ClientCapabilities): ClientCapabilitiesWire {
  return {
    version: capabilities.version,
    transport: {
      resourceBundleZip: capabilities.transport.resourceBundleZip,
      artifactBundleZip: capabilities.transport.artifactBundleZip,
      websocket: capabilities.transport.websocket,
      streaming: capabilities.transport.streaming,
    },
    execution: {
      workspace: {
        read: capabilities.execution.workspace.read,
        write: capabilities.execution.workspace.write,
        virtual: capabilities.execution.workspace.virtual,
      },
      packs: {
        local: capabilities.execution.packs.local,
        gitNative: capabilities.execution.packs.gitNative,
        package: capabilities.execution.packs.package,
        githubProvider: capabilities.execution.packs.githubProvider,
      },
      authoring: {
        backends: [...capabilities.execution.authoring.backends],
      },
    },
  };
}

export function encodeClientCapabilities(
  capabilities: ClientCapabilities,
): string {
  if (!(capabilities instanceof ClientCapabilities)) {
    throw new TypeError("capabilities must be ClientCapabilities");
  }
  return JSON.stringify(toWire(capabilities));
}
