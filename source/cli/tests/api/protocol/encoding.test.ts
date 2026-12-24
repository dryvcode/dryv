import { expect, test } from "bun:test";
import { encodeEngineRequest } from "#root/src/api/protocol/encoding.js";
import { parsePrepareResultText } from "#root/src/api/protocol/environment.js";
import {
  parseGenerationEventText,
  parsePlanResultText,
  parseServerInfoText,
} from "#root/src/api/protocol/parsers.js";
import {
  ArtifactChunk,
  ArtifactStarted,
  GenerationCompleted,
} from "#root/src/contracts/api.js";
import { EngineRequest, VirtualFile } from "#root/src/contracts/foundation.js";

test("engine requests use the canonical project workspace shape", () => {
  const request = new EngineRequest("request-1", [
    new VirtualFile("dryv.yaml", "version: dryv/v1alpha1\n"),
  ]);

  const encoded = JSON.parse(
    encodeEngineRequest(request, "validate"),
  ) as Record<string, unknown>;
  expect(encoded.contract_version).toBe("dryv.engine/v1alpha1");
  expect(encoded.operation).toBe("validate");
  expect(encoded).not.toHaveProperty("files");
  expect(encoded).not.toHaveProperty("configuration");
  expect(encoded.project).toEqual({
    entrypoint: "dryv.yaml",
    workspace: {
      files: [
        {
          kind: "text",
          path: "dryv.yaml",
          content: "version: dryv/v1alpha1\n",
        },
      ],
    },
  });
});

test("server discovery parses engine, client session, and connected template server fields", () => {
  const info = parseServerInfoText(
    JSON.stringify({
      kind: "DRYV_API",
      name: "dryv-api",
      version: "0.0.0",
      protocol_version: "dryv.api/v1alpha1",
      url: "http://127.0.0.1:8750",
      max_request_body_bytes: 64 * 1024 * 1024,
      capabilities: [
        "prepare",
        "authoring_stream",
        "template_server_discovery",
        "client_sessions",
        "activity_subscriptions",
        "activity_replay",
      ],
      engine: {
        contract_version: "dryv.engine/v1alpha1",
        engine_version: "0.1.0",
        workflows: ["project.validate", "project.plan", "project.generate"],
        operations: ["prepare", "validate", "plan", "generate"],
        documents: [
          { family: "ir", version: "dryv.ir/v1alpha1" },
          { family: "usage", version: "dryv/v1alpha1" },
        ],
        workspace_file_kinds: ["text", "binary"],
        environment_protocol_versions: ["dryv.environment/v1alpha1"],
        authoring_protocol_versions: ["dryv.authoring/v1alpha1"],
        runtime_ir_versions: ["dryv.ir/v1alpha1"],
      },
      template_servers: [
        {
          kind: "TEMPLATE_SERVER",
          name: "jinja",
          version: "0.1.0",
          protocol_version: "dryv.templates/v1alpha1",
          ready: true,
          url: "http://127.0.0.1:8765",
          websocket_url: "ws://127.0.0.1:8765/v1/ws",
          session_url: "http://127.0.0.1:8765/v1/sessions",
          capabilities: ["template.upload", "render.file"],
        },
      ],
      client_session: {
        protocol_version: "dryv.client-session/v1alpha1",
        websocket_url: "ws://127.0.0.1:8750/v1/session",
        heartbeat_interval_seconds: 20,
        heartbeat_timeout_seconds: 60,
        streams: ["system", "project", "build"],
      },
    }),
  );

  expect(info.url).toBe("http://127.0.0.1:8750");
  expect(info.maxRequestBodyBytes).toBe(64 * 1024 * 1024);
  expect(info.engine.workflows).toEqual([
    "project.validate",
    "project.plan",
    "project.generate",
  ]);
  expect(info.engine.authoringProtocolVersions).toEqual([
    "dryv.authoring/v1alpha1",
  ]);
  expect(info.engine.runtimeIRVersions).toEqual(["dryv.ir/v1alpha1"]);
  expect(info.engine.workspaceFileKinds).toEqual(["text", "binary"]);
  expect(info.templateServers).toHaveLength(1);
  expect(info.templateServers[0]?.name).toBe("jinja");
  expect(info.templateServers[0]?.url).toBe("http://127.0.0.1:8765");
  expect(info.templateServers[0]?.websocketUrl).toBe(
    "ws://127.0.0.1:8765/v1/ws",
  );
  expect(info.clientSession?.protocolVersion).toBe(
    "dryv.client-session/v1alpha1",
  );
  expect(info.clientSession?.websocketUrl).toBe(
    "ws://127.0.0.1:8750/v1/session",
  );
  expect(info.clientSession?.streams).toEqual(["system", "project", "build"]);
});

test("prepare parser omits an unspecified resource expected kind", () => {
  const result = parsePrepareResultText(
    JSON.stringify({
      contract_version: "dryv.engine/v1alpha1",
      request_id: "prepare-1",
      state: "needs_environment",
      requirements: [
        {
          operation: "resource.read",
          requirementId: "resource-1",
          reason: "load author manifest",
          path: "dryv.author.yaml",
        },
      ],
      authoring: null,
      diagnostics: [],
    }),
  );

  const requirement = result.requirements[0];
  expect(requirement?.operation).toBe("resource.read");
  if (requirement?.operation === "resource.read") {
    expect(requirement).not.toHaveProperty("expectedKind");
  }
});

test("plan parser rejects compressed legacy artifacts", () => {
  expect(() =>
    parsePlanResultText(
      JSON.stringify({
        contract_version: "dryv.engine/v1alpha1",
        request_id: "plan-1",
        success: true,
        artifacts: [
          {
            pack: "types",
            artifact: "schema",
            role: "source",
            path: "src/user.ts",
            action: "write",
            depends_on: ["src/base.ts"],
            trace: [
              { kind: "schema", id: "User", reason: "matched schema template" },
            ],
          },
        ],
        diagnostics: [],
      }),
    ),
  ).toThrow("unsupported fields");
});

test.each([
  { axis: "subject", key: "schema:User", subject: "schema" },
  { axis: "scope", key: "accounts.Admin", subject: null },
])(
  "plan parser accepts current typed planner artifacts for $axis",
  (partition) => {
    const result = parsePlanResultText(
      JSON.stringify({
        contract_version: "dryv.engine/v1alpha1",
        request_id: "plan-current",
        success: true,
        artifacts: [
          {
            id: "artifact:nestjs:entity:user",
            pack: "nestjs",
            pack_key: "examples.nestjs",
            template: "entity",
            source: "packs/nestjs/templates/src/{entity}/$(name).ts.hbs",
            path: "src/user.entity.ts",
            mode: "rendered",
            ownership: "managed",
            renderer: "handlebars",
            partition,
            subjects: [
              { subject: "schema", ref: "#/schemas/User", part: null },
            ],
            symbols: [{ key: null, value: "UserEntity" }],
            dependencies: [
              {
                template: "enum",
                consumer: {
                  subject: "schema",
                  ref: "#/schemas/User",
                  part: null,
                },
                subject: {
                  subject: "property.enum",
                  ref: "#/properties/enums/Status",
                  part: null,
                },
                path: "src/status.enum.ts",
                symbols: [{ key: null, value: "Status" }],
                pack: "nestjs",
                slot: "enums",
              },
            ],
            exports: [
              {
                template: "barrel",
                path: "src/index.ts",
                symbols: [{ key: "entity", value: "UserEntity" }],
              },
            ],
            trace: {
              pack_activation: "nestjs",
              pack_key: "examples.nestjs",
              template: "entity",
              selection: "entities",
              source: "packs/nestjs/templates/src/{entity}/$(name).ts.hbs",
              output_name: "user",
              output_path: ["src"],
              renderer_extension: ".hbs",
            },
          },
        ],
        diagnostics: [],
      }),
    );

    const artifact = result.artifacts[0];
    expect(artifact?.id).toBe("artifact:nestjs:entity:user");
    expect(artifact?.pack).toBe("nestjs");
    expect(artifact?.packKey).toBe("examples.nestjs");
    expect(artifact?.template).toBe("entity");
    expect(artifact?.source).toBe(
      "packs/nestjs/templates/src/{entity}/$(name).ts.hbs",
    );
    expect(artifact?.mode).toBe("rendered");
    expect(artifact?.ownership).toBe("managed");
    expect(artifact?.renderer).toBe("handlebars");
    expect(artifact?.partition?.key).toBe(partition.key);
    expect(artifact?.partition?.axis).toBe(partition.axis);
    expect(artifact?.subjects[0]?.ref).toBe("#/schemas/User");
    expect(artifact?.symbols[0]?.value).toBe("UserEntity");
    expect(artifact?.dependencies[0]?.path).toBe("src/status.enum.ts");
    expect(artifact?.dependencies[0]?.slot).toBe("enums");
    expect(artifact?.exports[0]?.symbols[0]?.value).toBe("UserEntity");
    expect(artifact?.trace.packActivation).toBe("nestjs");
    expect(artifact?.trace.outputPath).toEqual(["src"]);
  },
);

test("generation parser preserves renderer metadata and binary chunk encoding", () => {
  const started = parseGenerationEventText(
    JSON.stringify({
      api_version: "dryv.api/v1alpha1",
      request_id: "generate-1",
      type: "artifact.started",
      id: "artifact:assets:logo",
      pack: "assets",
      artifact: "logo",
      role: "asset",
      kind: "binary",
      path: "public/logo.bin",
      action: "write",
      trace: [],
    }),
  );
  expect(started).toBeInstanceOf(ArtifactStarted);
  if (started instanceof ArtifactStarted) {
    expect(started.pack).toBe("assets");
    expect(started.id).toBe("artifact:assets:logo");
    expect(started.role).toBe("asset");
    expect(started.kind).toBe("binary");
  }

  const legacyStarted = parseGenerationEventText(
    JSON.stringify({
      api_version: "dryv.api/v1alpha1",
      request_id: "generate-1",
      type: "artifact.started",
      pack: "assets",
      artifact: "artifact:assets:logo",
      role: "asset",
      kind: "binary",
      path: "public/logo.bin",
      action: "write",
      trace: [],
    }),
  );
  expect(legacyStarted).toBeInstanceOf(ArtifactStarted);
  if (legacyStarted instanceof ArtifactStarted) {
    expect(legacyStarted.id).toBe("artifact:assets:logo");
  }

  const chunk = parseGenerationEventText(
    JSON.stringify({
      api_version: "dryv.api/v1alpha1",
      request_id: "generate-1",
      type: "artifact.chunk",
      path: "public/logo.bin",
      content: "AAE=",
      encoding: "base64",
    }),
  );
  expect(chunk).toBeInstanceOf(ArtifactChunk);
  if (chunk instanceof ArtifactChunk) expect(chunk.encoding).toBe("base64");

  const completed = parseGenerationEventText(
    JSON.stringify({
      api_version: "dryv.api/v1alpha1",
      request_id: "generate-1",
      type: "generation.completed",
      trace: {
        version: "dryv.trace/v1alpha1",
        nodes: [
          {
            id: "node:plan",
            phase: "planning",
            subject: "src/user.ts",
            references: ["schema:User"],
            reason: "selected",
          },
        ],
        artifacts: [
          {
            artifact: "nestjs:entity",
            path: "src/user.ts",
            nodeIds: ["node:plan"],
            requestedPaths: ["schema.name"],
            materializedPaths: ["schema.name"],
            unmaterializedPaths: ["schema.relations"],
            context: [
              {
                path: "schema.name",
                provider: "schema",
                provenance: "semantic",
              },
            ],
          },
        ],
        replay: [
          {
            kind: "rendered",
            subject: "src/user.ts",
            digest:
              "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
          },
        ],
        metrics: [
          {
            name: "context.bytes",
            value: 42,
            unit: "bytes",
            artifact: "nestjs:entity",
          },
        ],
        valuesRedacted: true,
      },
      evidence: {
        version: "dryv.generation-evidence/v1alpha1",
        trace: {
          version: "dryv.trace/v1alpha1",
          nodes: [],
          artifacts: [],
          replay: [],
          metrics: [],
          valuesRedacted: true,
        },
        artifacts: [
          {
            id: "artifact:nestjs:entity:user",
            pack: "nestjs",
            pack_key: "examples.nestjs",
            template: "entity",
            source: "packs/nestjs/templates/src/{entity}/$(name).ts.hbs",
            path: "src/user.entity.ts",
            mode: "rendered",
            ownership: "managed",
            renderer: "handlebars",
            partition: {
              axis: "subject",
              key: "schema:User",
              subject: "schema",
            },
            subjects: [
              { subject: "schema", ref: "#/schemas/User", part: null },
            ],
            symbols: [{ key: null, value: "UserEntity" }],
            dependencies: [],
            exports: [],
            trace: {
              pack_activation: "nestjs",
              pack_key: "examples.nestjs",
              template: "entity",
              selection: "entities",
              source: "packs/nestjs/templates/src/{entity}/$(name).ts.hbs",
              output_name: "user",
              output_path: ["src"],
              renderer_extension: ".hbs",
            },
          },
        ],
      },
      changeAnalysis: {
        version: "dryv.change-analysis/v1alpha1",
        causes: [
          {
            id: "cause:1",
            kind: "template-resource",
            subject: "artifact:nestjs:entity:user",
            previousDigest:
              "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            currentDigest:
              "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            affectedArtifacts: ["artifact:nestjs:entity:user"],
          },
        ],
        effects: [
          {
            id: "effect:1",
            kind: "symbol-changed",
            artifact: "artifact:nestjs:entity:user",
            previousPath: "src/user.entity.ts",
            currentPath: "src/user.entity.ts",
            causes: ["cause:1"],
          },
        ],
      },
    }),
  );
  expect(completed).toBeInstanceOf(GenerationCompleted);
  if (completed instanceof GenerationCompleted) {
    expect(completed.trace?.version).toBe("dryv.trace/v1alpha1");
    expect(completed.trace?.valuesRedacted).toBe(true);
    expect(completed.trace?.nodes[0]?.phase).toBe("planning");
    expect(completed.trace?.artifacts[0]?.artifact).toBe("nestjs:entity");
    expect(completed.trace?.artifacts[0]?.context[0]?.provenance).toBe(
      "semantic",
    );
    expect(completed.trace?.replay[0]?.digest).toBe(
      "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    );
    expect(completed.trace?.metrics[0]?.value).toBe(42);
    expect(completed.evidence?.artifacts[0]?.symbols[0]?.value).toBe(
      "UserEntity",
    );
    expect(completed.changeAnalysis?.effects[0]?.kind).toBe("symbol-changed");
    expect(completed.actions).toEqual([]);
  }

  const withActions = parseGenerationEventText(
    JSON.stringify({
      api_version: "dryv.api/v1alpha1",
      request_id: "generate-1",
      type: "generation.completed",
      trace: null,
      actions: [
        {
          id: "format",
          stage: "files",
          destination: "app",
          directory: ".",
          origins: ["server"],
          candidate: "prettier",
          files: ["src/a.ts"],
          invocations: [
            {
              argv: ["prettier", "--write", "src/a.ts"],
              scope: null,
              optional: false,
            },
          ],
        },
        {
          id: "typecheck",
          stage: "final",
          destination: "app",
          directory: ".",
          origins: ["server"],
          candidate: "tsc",
          files: [],
          invocations: [{ argv: ["tsc"], scope: null, optional: true }],
        },
      ],
    }),
  );
  expect(withActions).toBeInstanceOf(GenerationCompleted);
  if (withActions instanceof GenerationCompleted) {
    expect(
      withActions.actions.map((item) => [
        item.id,
        item.stage,
        item.invocations[0]?.argv,
      ]),
    ).toEqual([
      ["format", "files", ["prettier", "--write", "src/a.ts"]],
      ["typecheck", "final", ["tsc"]],
    ]);
  }
});

test("plan preserves typed delivery obligations and rejects unknown ownership", () => {
  const item = {
    id: "service",
    role: "service",
    operation: "#/operations/demo.List",
    owner: "db",
    mode: "generated",
    facet: "RPC",
    contract: "digest",
    facts: [],
    dependencies: [],
    guarantees: [],
    symbols: ["list"],
    obligations: ["read"],
  };
  const plan = () =>
    parsePlanResultText(
      JSON.stringify({
        contract_version: "dryv.engine/v1alpha1",
        request_id: "test",
        success: true,
        diagnostics: [],
        artifacts: [],
        deliveries: [
          {
            source: "main",
            application: "",
            required: ["RPC:#/operations/demo.List"],
            excluded: [],
            responsibilities: [item],
          },
        ],
      }),
    );
  expect(plan().deliveries[0]?.responsibilities[0]?.obligations).toEqual([
    "read",
  ]);
  item.role = "assumed";
  expect(plan).toThrow("invalid delivery role");
});
