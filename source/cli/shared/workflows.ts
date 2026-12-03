export type EngineWorkflow =
  | "project.validate"
  | "project.plan"
  | "project.generate"
  | "pack.validate"
  | "pack.test"
  | "author.validate"
  | "author.test";

export const ENGINE_WORKFLOW_IDS: readonly EngineWorkflow[] = Object.freeze([
  "project.validate",
  "project.plan",
  "project.generate",
  "pack.validate",
  "pack.test",
  "author.validate",
  "author.test",
]);

export type WorkflowArtifact =
  | "project"
  | "pack"
  | "author"
  | "template-server"
  | "server";

export type WorkflowCapabilityId =
  | "project.init"
  | "project.build"
  | "project.validate"
  | "project.doctor"
  | "project.plan"
  | "project.generate"
  | "project.apply"
  | "project.status"
  | "project.explain"
  | "pack.init"
  | "pack.inspect"
  | "pack.validate"
  | "pack.doctor"
  | "pack.test"
  | "author.init"
  | "author.inspect"
  | "author.validate"
  | "author.doctor"
  | "author.test"
  | "template-server.init"
  | "template-server.inspect"
  | "template-server.validate"
  | "template-server.doctor"
  | "template-server.test"
  | "server.init"
  | "server.inspect"
  | "server.validate"
  | "server.doctor";

export interface WorkflowCapability {
  readonly id: WorkflowCapabilityId;
  readonly artifact: WorkflowArtifact;
  readonly verb: string;
  readonly supported: boolean;
  readonly mutating: boolean;
  readonly requiresFilesystem: boolean;
  readonly requiresProcess: boolean;
  readonly requiresApi: boolean;
  readonly interactive: boolean;
  readonly json: boolean;
}

export interface DryvWorkflowCapabilities {
  readonly version: "dryv.capabilities/v1alpha1";
  readonly workflows: readonly WorkflowCapability[];
}

export interface WorkflowDefinition
  extends Omit<WorkflowCapability, "supported"> {
  readonly engineWorkflow?: EngineWorkflow;
  readonly implemented: boolean;
}

export const WORKFLOW_DEFINITIONS: readonly WorkflowDefinition[] =
  Object.freeze([
    {
      id: "project.init",
      artifact: "project",
      verb: "init",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: true,
      json: true,
    },
    {
      id: "project.build",
      artifact: "project",
      verb: "build",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: true,
      json: true,
    },
    {
      id: "project.validate",
      artifact: "project",
      verb: "validate",
      implemented: true,
      engineWorkflow: "project.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: true,
      json: true,
    },
    {
      id: "project.doctor",
      artifact: "project",
      verb: "doctor",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "project.plan",
      artifact: "project",
      verb: "plan",
      implemented: true,
      engineWorkflow: "project.plan",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: true,
      json: true,
    },
    {
      id: "project.generate",
      artifact: "project",
      verb: "generate",
      implemented: true,
      engineWorkflow: "project.generate",
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: true,
      json: true,
    },
    {
      id: "project.apply",
      artifact: "project",
      verb: "apply",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "project.status",
      artifact: "project",
      verb: "status",
      implemented: true,
      engineWorkflow: "project.generate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: true,
      json: true,
    },
    {
      id: "project.explain",
      artifact: "project",
      verb: "explain",
      implemented: true,
      engineWorkflow: "project.generate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: true,
      json: true,
    },
    {
      id: "pack.init",
      artifact: "pack",
      verb: "init",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: true,
      json: true,
    },
    {
      id: "pack.inspect",
      artifact: "pack",
      verb: "inspect",
      implemented: true,
      engineWorkflow: "pack.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "pack.validate",
      artifact: "pack",
      verb: "validate",
      implemented: true,
      engineWorkflow: "pack.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "pack.doctor",
      artifact: "pack",
      verb: "doctor",
      implemented: true,
      engineWorkflow: "pack.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "pack.test",
      artifact: "pack",
      verb: "test",
      implemented: true,
      engineWorkflow: "pack.test",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "author.init",
      artifact: "author",
      verb: "init",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: true,
      json: true,
    },
    {
      id: "author.inspect",
      artifact: "author",
      verb: "inspect",
      implemented: true,
      engineWorkflow: "author.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "author.validate",
      artifact: "author",
      verb: "validate",
      implemented: true,
      engineWorkflow: "author.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "author.doctor",
      artifact: "author",
      verb: "doctor",
      implemented: true,
      engineWorkflow: "author.validate",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "author.test",
      artifact: "author",
      verb: "test",
      implemented: true,
      engineWorkflow: "author.test",
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: false,
      json: true,
    },
    {
      id: "template-server.init",
      artifact: "template-server",
      verb: "init",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: true,
      json: true,
    },
    {
      id: "template-server.inspect",
      artifact: "template-server",
      verb: "inspect",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "template-server.validate",
      artifact: "template-server",
      verb: "validate",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "template-server.doctor",
      artifact: "template-server",
      verb: "doctor",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "template-server.test",
      artifact: "template-server",
      verb: "test",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "server.init",
      artifact: "server",
      verb: "init",
      implemented: true,
      mutating: true,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: true,
      json: true,
    },
    {
      id: "server.inspect",
      artifact: "server",
      verb: "inspect",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "server.validate",
      artifact: "server",
      verb: "validate",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: false,
      requiresApi: false,
      interactive: false,
      json: true,
    },
    {
      id: "server.doctor",
      artifact: "server",
      verb: "doctor",
      implemented: true,
      mutating: false,
      requiresFilesystem: true,
      requiresProcess: true,
      requiresApi: true,
      interactive: false,
      json: true,
    },
  ]);

export function workflowIds(): readonly WorkflowCapabilityId[] {
  return Object.freeze(WORKFLOW_DEFINITIONS.map((definition) => definition.id));
}

export function composeWorkflowCapabilities(
  engineWorkflows: readonly EngineWorkflow[],
): DryvWorkflowCapabilities {
  const engine = new Set(engineWorkflows);
  return Object.freeze({
    version: "dryv.capabilities/v1alpha1",
    workflows: Object.freeze(
      WORKFLOW_DEFINITIONS.map((definition) =>
        Object.freeze({
          id: definition.id,
          artifact: definition.artifact,
          verb: definition.verb,
          supported:
            definition.implemented &&
            (definition.engineWorkflow === undefined ||
              engine.has(definition.engineWorkflow)),
          mutating: definition.mutating,
          requiresFilesystem: definition.requiresFilesystem,
          requiresProcess: definition.requiresProcess,
          requiresApi: definition.requiresApi,
          interactive: definition.interactive,
          json: definition.json,
        }),
      ),
    ),
  });
}
