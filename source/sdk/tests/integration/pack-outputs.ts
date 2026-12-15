#!/usr/bin/env bun
/** Render official packs through a running Engine. Each project and trust store is disposable. */
import { match, strictEqual } from "node:assert";
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { cliCommand } from "#repo/source/sdk/checks/cli.ts";

const root = resolve(import.meta.dir, "../../../..");
const fixture = join(root, "source/sdk/tests/fixtures/projects/pack-outputs");
const cli = cliCommand();

function run(command: string[], cwd: string, state: string) {
  const result = Bun.spawnSync(command, {
    cwd,
    env: {
      ...process.env,
      XDG_STATE_HOME: state,
      GOPROXY: "off",
      GOTOOLCHAIN: "local",
    },
    stderr: "inherit",
  });
  if (result.exitCode !== 0)
    throw new Error(command.join(" ") + "\n" + result.stdout.toString());
}

for (const pack of [
  "persistence/active-record-models",
  "persistence/sqlalchemy-models",
  "persistence/fluent-models",
  "persistence/slick-tables",
  "validation/aeson-validation",
  "backend/scotty-backend",
  "validation/json-schema",
  "documentation/openapi",
  "clients/go-client-sdk",
]) {
  const temp = mkdtempSync(join(tmpdir(), "dryv-pack-outputs-"));
  const project = join(temp, "app");
  const state = join(temp, "state");
  const out = join(project, "generated");
  const file = (name: string) => readFileSync(join(out, name), "utf8");
  try {
    cpSync(fixture, project, { recursive: true });
    cpSync(join(root, "packs/unit", pack), join(project, "packs/subject"), {
      recursive: true,
    });
    const $ref = "#/stores/main";
    writeFileSync(
      join(project, "dryv.yaml"),
      Bun.YAML.stringify({
        version: "dryv/v1alpha1",
        sources: {
          authoring: { main: { type: "ir", path: "dryv.ir.yaml" } },
          packs: { local: { path: "packs" } },
        },
        destinations: { output: { path: "generated" } },
        authoring: { source: { $ref: "#/sources/authoring/main" } },
        packs: {
          subject: {
            source: { $ref: "#/sources/packs/local", path: "subject" },
            destination: { $ref: "#/destinations/output" },
            ...(pack.startsWith("persistence/") ? { store: { $ref } } : {}),
          },
        },
      }),
    );
    run([...cli, "trust", "--root", project, "--yes"], root, state);
    run([...cli, "generate", "--yes"], project, state);
    switch (pack) {
      case "clients/go-client-sdk":
        match(file("search_operation.go"), /func SearchCall\(/);
        run(["go", "test", "./..."], out, state);
        break;
      case "persistence/active-record-models":
        match(
          file("lib/dryv_active_record_models.rb"),
          /require_relative "entities\/catalog_item"/,
        );
        match(
          file("lib/entities/catalog_item.rb"),
          /\n  class CatalogItemEntity /,
        );
        break;
      case "persistence/sqlalchemy-models":
        match(
          file("src/dryv_entities/models/__init__.py"),
          /from .catalog_item import CatalogItemEntity/,
        );
        run(["python3", "-m", "compileall", "-q", "src"], out, state);
        break;
      case "persistence/fluent-models":
        match(
          file("Sources/DryvPersistence/Entities/CatalogItem.swift"),
          /class CatalogItemEntity: Model/,
        );
        break;
      case "persistence/slick-tables":
        match(
          file("src/main/scala/dryv/generated/persistence/DryvTables.scala"),
          /with CatalogItemTableSupport/,
        );
        match(
          file(
            "src/main/scala/dryv/generated/persistence/tables/CatalogItemTable.scala",
          ),
          /\ntrait CatalogItemTableSupport/,
        );
        break;
      case "validation/aeson-validation":
        match(
          file("dryv-aeson-validation.cabal"),
          /Dryv\.Generated\.Validation\.Models\.CatalogItem/,
        );
        match(
          file("src/Dryv/Generated/Validation/Models/CatalogItem.hs"),
          /\n      <\*> o \.: "title"/,
        );
        break;
      case "backend/scotty-backend":
        match(
          file("src/Dryv/Routes/CatalogDiscoveryRoutes.hs"),
          /\n    searchQRaw <- queryValues "q"/,
        );
        break;
      case "documentation/openapi":
      case "validation/json-schema": {
        if (pack === "documentation/openapi") {
          const api = JSON.parse(file("openapi.json"));
          strictEqual(
            api.paths["/search"].get.operationId,
            "#/operations/catalog.Search",
          );
        }
        const schema = JSON.parse(file("schemas/catalog_search.schema.json"));
        strictEqual(
          schema.properties.matrix.additionalProperties.items.items.items.type,
          "string",
        );
        break;
      }
    }
    console.log("Passed", pack);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}
