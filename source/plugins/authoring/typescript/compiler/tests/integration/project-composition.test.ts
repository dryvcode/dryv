import { expect, test } from "bun:test";
import { dryv, field, property, schema } from "@dryvcode/author";
import { recordsFromState } from "#root/src/mapping/document.js";
import { validateAuthorState } from "#root/src/validation/state.js";

function compose(reverse = false) {
  const domain = dryv.group({ name: "domain" });
  const ids = domain.properties({ Id: property.string.uuid() });
  domain.schemas({ Customer: schema({ id: field(ids.Id) }) });
  const api = dryv.app({ name: "api" }).groups(domain);
  api.group({ name: "api.orders" });
  const db = dryv.app({ name: "database" }).groups(domain);
  return dryv
    .project({ name: "shop" })
    .apps(...(reverse ? [db, api] : [api, db]))
    .snapshot();
}

test("project compiles shared declarations once and has no synthetic project application", () => {
  const state = compose();
  validateAuthorState(state);
  const records = recordsFromState(state, "contracts/index.ts");
  expect(
    records.filter((r) => r.kind === "application").map((r) => r.name),
  ).toEqual(["api", "database"]);
  expect(records.filter((r) => r.kind === "schema").map((r) => r.name)).toEqual(
    ["domain.Customer"],
  );
  expect(records).toEqual(
    recordsFromState(compose(true), "contracts/index.ts"),
  );
});

test("distinct groups claiming one identity are rejected instead of overwritten", () => {
  const a = dryv.app({ name: "a" }).groups(dryv.group({ name: "shared" }));
  const b = dryv.app({ name: "b" }).groups(dryv.group({ name: "shared" }));
  expect(() => dryv.project({ name: "shop" }).apps(a, b).snapshot()).toThrow(
    "conflicting group shared",
  );
  expect(() =>
    dryv.project({ name: "shop" }).apps(a, dryv.app({ name: "a" })),
  ).toThrow("duplicate project application");
  expect(() => dryv.project({ name: "empty" }).snapshot()).toThrow(
    "at least one application",
  );
});

test("operation connections preserve provider app and do not imply hosting", async () => {
  const { operation } = await import("@dryvcode/author");
  const domain = dryv.group({ name: "domain" });
  const ops = domain.operations({ CreateOrder: operation() });
  const database = dryv
    .app({ name: "database" })
    .groups(domain)
    .provides(ops.CreateOrder);
  const web = dryv
    .app({ name: "web" })
    .groups(domain)
    .consumes(database, ops.CreateOrder);
  const records = recordsFromState(
    dryv.project({ name: "shop" }).apps(database, web).snapshot(),
    "contracts/index.ts",
  );
  expect(
    records.find(
      (record) => record.kind === "application" && record.name === "web",
    )?.value,
  ).toMatchObject({
    consumes: [
      {
        application: { $ref: "#/applications/database" },
        operation: { $ref: "#/operations/domain.CreateOrder" },
      },
    ],
  });
});
