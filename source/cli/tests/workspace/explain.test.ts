import { expect, test } from "bun:test";

import {
  ArtifactGenerationTrace,
  AuthoringSourceLocation,
  AuthoringSourceProvenance,
  ChangeAnalysis,
  ChangeCause,
  ContextValueTrace,
  DeterminantFingerprint,
  GeneratedEffect,
  GenerationEvidence,
  GenerationMetric,
  GenerationTrace,
  GenerationTraceNode,
  ReplayDigest,
  SemanticRecordFingerprint,
} from "#root/src/contracts/api.js";
import {
  PlannedArtifact,
  PlannedArtifactTrace,
  PlannedExportMember,
  PlannedGeneratedDependency,
  PlannedPartition,
  PlannedSubject,
  PlannedSymbol,
} from "#root/src/contracts/foundation.js";
import type { DriftFact } from "#root/src/workspace/drift.js";
import { explainArtifact, explainChange } from "#root/src/workspace/explain.js";

const digestA =
  "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const digestB =
  "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

function plannedArtifact(): PlannedArtifact {
  const subject = new PlannedSubject("schema", "schema.users.User");
  return new PlannedArtifact(
    "artifact:user-model",
    "nestjs",
    "backend",
    "entity.hbs",
    "templates/entity.hbs",
    "src/users/user.entity.ts",
    "rendered",
    "managed",
    "handlebars",
    new PlannedPartition("subject", "schema.users.User", "schema.users.User"),
    [subject],
    [new PlannedSymbol("class", "UserEntity")],
    [
      new PlannedGeneratedDependency(
        "index.hbs",
        subject,
        subject,
        "src/users/index.ts",
      ),
    ],
    [
      new PlannedExportMember("index.hbs", "src/users/index.ts", [
        new PlannedSymbol("export", "UserEntity"),
      ]),
    ],
    new PlannedArtifactTrace(
      "inject/backend/nestjs",
      "backend",
      "entity.hbs",
      "entities",
      "templates/entity.hbs",
      "entity",
    ),
  );
}

function evidence(): GenerationEvidence {
  return new GenerationEvidence(
    "dryv.generation-evidence/v1alpha1",
    new GenerationTrace(
      "dryv.trace/v1alpha1",
      [
        new GenerationTraceNode(
          "node:render",
          "render",
          "src/users/user.entity.ts",
          ["schema.users.User"],
        ),
      ],
      [
        new ArtifactGenerationTrace(
          "artifact:user-model",
          "src/users/user.entity.ts",
          ["node:render"],
          ["schema.fields"],
          ["schema.fields.name"],
          ["schema.fields.internal"],
          [
            new ContextValueTrace(
              "schema.fields.name",
              "schema-provider",
              "semantic",
              ["schema.users.User"],
            ),
          ],
          [
            new DeterminantFingerprint(
              "rendered",
              "artifact:user-model",
              digestA,
            ),
          ],
        ),
      ],
      [new SemanticRecordFingerprint("schema", "schema.users.User", digestA)],
      [
        new AuthoringSourceProvenance(
          "schema.users.User",
          new AuthoringSourceLocation("author.py", 12, 3),
          true,
        ),
      ],
      [new ReplayDigest("rendered", "artifact:user-model", digestA)],
      [
        new GenerationMetric(
          "render-cache-hit",
          0,
          "count",
          "artifact:user-model",
        ),
      ],
      true,
    ),
    [plannedArtifact()],
  );
}

function drift(): DriftFact {
  return {
    path: "src/users/user.entity.ts",
    artifact: "artifact:user-model",
    ownership: "managed",
    classification: "generation-change-only",
    currentDigest: digestA,
    baselineDigest: digestA,
    desiredDigest: digestB,
  };
}

function analysis(): ChangeAnalysis {
  return new ChangeAnalysis(
    "dryv.change-analysis/v1alpha1",
    [
      new ChangeCause(
        "C1",
        "semantic-record",
        "schema.users.User",
        digestA,
        digestB,
        ["artifact:user-model"],
      ),
      new ChangeCause(
        "C2",
        "template-resource",
        "entity.hbs",
        digestA,
        digestB,
        ["artifact:user-model"],
      ),
    ],
    [
      new GeneratedEffect(
        "E1",
        "artifact-changed",
        "artifact:user-model",
        "src/users/user.entity.ts",
        "src/users/user.entity.ts",
        ["C1", "C2"],
      ),
      new GeneratedEffect(
        "E2",
        "symbol-changed",
        "artifact:user-model",
        "src/users/user.entity.ts",
        "src/users/user.entity.ts",
        ["C1"],
      ),
      new GeneratedEffect(
        "E3",
        "generated-dependent-affected",
        "artifact:user-model",
        "src/users/index.ts",
        "src/users/index.ts",
        ["C1"],
      ),
    ],
  );
}

test("artifact explanation uses persisted generation evidence instead of source inference", () => {
  const explanation = explainArtifact(drift(), evidence(), analysis());

  expect(explanation.artifactId).toBe("artifact:user-model");
  expect(explanation.pack).toBe("nestjs");
  expect(explanation.packKey).toBe("backend");
  expect(explanation.template).toBe("entity.hbs");
  expect(explanation.selection).toBe("entities");
  expect(explanation.subjects).toEqual(["schema schema.users.User"]);
  expect(explanation.symbols).toEqual(["UserEntity"]);
  expect(explanation.dependencies).toEqual(["src/users/index.ts"]);
  expect(explanation.exports).toEqual(["src/users/index.ts"]);
  expect(explanation.causes.map((cause) => cause.id)).toEqual(["C1", "C2"]);
  expect(explanation.generatedDependents.map((effect) => effect.id)).toEqual([
    "E3",
  ]);
  expect(explanation.authoringProvenance).toEqual([
    "schema.users.User: author.py:12:3",
  ]);
  expect(explanation.projectImpact).toBe("not analysed");
  expect(explanation.conflict).toBe(false);
});

test("artifact explanation identifies manual drift combined with a definition change", () => {
  const explanation = explainArtifact(
    { ...drift(), classification: "manual-drift-and-generation-change" },
    evidence(),
    analysis(),
  );

  expect(explanation.conflict).toBe(true);
});

test("change explanation exposes the same cause and effect facts as JSON-ready data", () => {
  const explanation = explainChange(analysis());

  expect(explanation.analysisAvailable).toBe(true);
  expect(explanation.causes).toHaveLength(2);
  expect(explanation.effects).toHaveLength(3);
  expect(explanation.counts).toEqual({
    artifactsChanged: 1,
    symbolsChanged: 1,
    dependenciesChanged: 0,
    exportsChanged: 0,
    generatedDependentsAffected: 1,
  });
});

test("change explanation states when ChangeAnalysis is unavailable", () => {
  const explanation = explainChange(null);

  expect(explanation.analysisAvailable).toBe(false);
  expect(explanation.causes).toEqual([]);
  expect(explanation.effects).toEqual([]);
  expect(explanation.projectImpact).toBe("not analysed");
});
