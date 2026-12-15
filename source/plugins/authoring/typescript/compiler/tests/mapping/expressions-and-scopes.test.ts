import { describe, expect, test } from "bun:test";
import {
  context,
  dryv,
  duration,
  expression,
  field,
  policy,
  property,
  schema,
  value,
} from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";

describe("expressions and semantic scopes", () => {
  test("keeps an explicit null literal in a comparison", () => {
    const shared = dryv.group({ name: "shared" });
    shared.expressions({
      Unlabelled: expression.equal(context("value", "label"), value(null)),
    });

    const records = recordsFromState(
      dryv.app({ name: "nulls" }).groups(shared).snapshot(),
      "/authoring/nulls.ts",
    );

    expect(
      records.find((record) => record.kind === "expression")?.value.value,
    ).toEqual({
      operator: "equal",
      left: { context: "value", path: ["label"] },
      right: { value: null },
    });
  });

  test("lowers registered expression consumers", () => {
    const shared = dryv.group({ name: "shared" });
    const expressions = shared.expressions({
      CurrentDate: expression.date(
        expression.inTimeZone(expression.now(), "Africa/Nairobi"),
      ),
      DefaultLabel: value("unknown"),
      HasLabel: expression.notEqual(context("value", "label"), value("")),
    });

    const base = shared.properties({
      Text: property.string(),
      BirthDate: property.temporal.date({
        range: { max: expressions.CurrentDate },
      }),
    });

    shared.properties({
      OwnedLabel: property
        .composite({ label: field(base.Text) })
        .invariants(expressions.HasLabel),
    });

    shared.schemas({
      Profile: schema({
        label: field(base.Text).default(expressions.DefaultLabel),
      }),
    });

    const records = recordsFromState(
      dryv.app({ name: "expressions" }).groups(shared).snapshot(),
      "/authoring/expressions.ts",
    );

    expect(
      records.find(
        (record) =>
          record.kind === "expression" && record.name === "shared.CurrentDate",
      )?.value,
    ).toEqual({
      group: { $ref: "#/groups/shared" },
      value: {
        function: "date",
        value: {
          function: "in-time-zone",
          value: { function: "now" },
          time_zone: "Africa/Nairobi",
        },
      },
    });

    expect(
      records.find(
        (record) =>
          record.kind === "property-temporal" &&
          record.name === "shared.BirthDate",
      )?.value.range,
    ).toEqual({ max: { $ref: "#/expressions/shared.CurrentDate" } });

    expect(
      records.find(
        (record) =>
          record.kind === "property-composite" &&
          record.name === "shared.OwnedLabel",
      )?.value.invariants,
    ).toEqual([{ $ref: "#/expressions/shared.HasLabel" }]);

    expect(
      records.find(
        (record) =>
          record.kind === "schema" && record.name === "shared.Profile",
      )?.value.fields,
    ).toEqual(
      expect.objectContaining({
        label: expect.objectContaining({
          default: { $ref: "#/expressions/shared.DefaultLabel" },
        }),
      }),
    );
  });

  test("lowers the closed expression vocabulary exactly", () => {
    const core = dryv.group({ name: "core" });
    const base = core.expressions({
      One: value(1),
      TwoHours: duration({ hours: 2 }),
    });
    core.expressions({
      Arithmetic: expression.subtract(
        expression.add(base.One, value(5)),
        value(2),
      ),
      Both: expression.and(
        expression.equal(base.One, value(1)),
        expression.greaterThan(value(3), value(2)),
      ),
      Either: expression.or(
        expression.equal(value("a"), value("a")),
        expression.equal(value("b"), value("c")),
      ),
      Negated: expression.not(expression.equal(base.One, value(2))),
      DurationEqual: expression.equal(
        base.TwoHours,
        duration({ minutes: 120 }),
      ),
    });

    const records = recordsFromState(
      dryv.app({ name: "closed" }).groups(core).snapshot(),
      "/authoring/closed.ts",
    );
    const expressionValue = (name: string) =>
      records.find(
        (record) =>
          record.kind === "expression" && record.name === `core.${name}`,
      )?.value.value;

    expect(expressionValue("Arithmetic")).toEqual({
      operator: "subtract",
      values: [
        {
          operator: "add",
          values: [{ $ref: "#/expressions/core.One" }, { value: 5 }],
        },
        { value: 2 },
      ],
    });
    expect(expressionValue("Both")).toEqual({
      operator: "and",
      values: [
        {
          operator: "equal",
          left: { $ref: "#/expressions/core.One" },
          right: { value: 1 },
        },
        {
          operator: "greater-than",
          left: { value: 3 },
          right: { value: 2 },
        },
      ],
    });
    expect(expressionValue("Either")).toEqual({
      operator: "or",
      values: [
        {
          operator: "equal",
          left: { value: "a" },
          right: { value: "a" },
        },
        {
          operator: "equal",
          left: { value: "b" },
          right: { value: "c" },
        },
      ],
    });
    expect(expressionValue("Negated")).toEqual({
      operator: "not",
      value: {
        operator: "equal",
        left: { $ref: "#/expressions/core.One" },
        right: { value: 2 },
      },
    });
    expect(expressionValue("TwoHours")).toEqual({ duration: { hours: 2 } });
    expect(expressionValue("DurationEqual")).toEqual({
      operator: "equal",
      left: { $ref: "#/expressions/core.TwoHours" },
      right: { duration: { minutes: 120 } },
    });
  });

  test("lowers policy context and rule through registered refs", () => {
    const users = dryv.group({ name: "users" });
    const properties = users.properties({ Id: property.string.uuid() });
    const schemas = users.schemas({
      User: schema({ id: field(properties.Id) }),
    });
    const expressions = users.expressions({
      CanReadRule: expression.equal(
        context("actor", "id"),
        context("resource", "id"),
      ),
    });
    users.policies({
      CanRead: policy()
        .requires({ actor: schemas.User, resource: schemas.User })
        .provides({ id: properties.Id })
        .rule(expressions.CanReadRule),
    });

    const records = recordsFromState(
      dryv.app({ name: "policies" }).groups(users).snapshot(),
      "/authoring/policies.ts",
    );
    const record = records.find(
      (item) => item.kind === "policy" && item.name === "users.CanRead",
    );

    expect(record?.value).toEqual(
      expect.objectContaining({
        group: { $ref: "#/groups/users" },
        context: {
          requires: {
            actor: { $ref: "#/schemas/users.User" },
            resource: { $ref: "#/schemas/users.User" },
          },
          provides: {
            id: { $ref: "#/properties/primitives/users.Id" },
          },
        },
        rule: { $ref: "#/expressions/users.CanReadRule" },
      }),
    );
  });

  test("preserves only declared group and application scope", () => {
    const root = dryv.group({ name: "root" });
    const rootPolicies = root.policies({ RootAccess: policy().custom() });
    root.policies(rootPolicies.RootAccess).facets({ http: { root: "/root" } });

    const child = dryv
      .group({ name: "child" })
      .parent(root)
      .facets({ http: { root: "/child" } });
    const childPolicies = child.policies({ ChildAccess: policy().custom() });
    child.policies(childPolicies.ChildAccess);

    const app = dryv
      .app({ name: "scope-app", description: "scope test" })
      .groups(root, child)
      .policies(rootPolicies.RootAccess)
      .facets({ http: { root: "/api" } });

    const records = recordsFromState(app.snapshot(), "/authoring/scopes.ts");
    const rootRecord = records.find(
      (record) => record.kind === "group" && record.name === "root",
    );
    const childRecord = records.find(
      (record) => record.kind === "group" && record.name === "child",
    );
    const appRecord = records.find(
      (record) => record.kind === "application" && record.name === "scope-app",
    );

    expect(rootRecord?.value).toEqual({
      policies: [{ $ref: "#/policies/root.RootAccess" }],
      facets: { http: { root: "/root" } },
    });
    expect(childRecord?.value).toEqual({
      parent: { $ref: "#/groups/root" },
      policies: [{ $ref: "#/policies/child.ChildAccess" }],
      facets: { http: { root: "/child" } },
    });
    expect(appRecord?.value).toEqual({
      description: "scope test",
      groups: [{ $ref: "#/groups/child" }, { $ref: "#/groups/root" }],
      policies: [{ $ref: "#/policies/root.RootAccess" }],
      facets: { http: { root: "/api" } },
      surfaces: [],
    });
  });
});
