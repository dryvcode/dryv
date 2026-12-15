import { describe, expect, test } from "bun:test";
import {
  dryv,
  event,
  failure,
  field,
  http,
  inputFrom,
  operation,
  operationStep,
  outputFrom,
  part,
  path as httpPath,
  policy,
  property,
  queryObject,
  respond,
  schema,
  surface,
  view,
  workflow,
} from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";

function records() {
  const core = dryv.group({ name: "core" });
  const lookup = core.feature("UserLookup");
  const values = {
    ...lookup.properties({ Id: property.string.uuid() }),
    ...core.properties({ Text: property.string() }),
  };
  const schemas = {
    ...lookup.schemas({
      User: schema({ id: field(values.Id), name: field(values.Text) }),
    }),
    ...core.schemas({
      UpdateUser: schema({
        id: field(values.Id),
        name: field(values.Text),
      }),
      UserQuery: schema({
        name: field(values.Text).optional(),
      }),
    }),
  };
  const failures = lookup.failures({
    NotFound: failure("not_found"),
  });
  const policies = core.policies({
    CurrentTenant: policy()
      .custom()
      .provides({ id: values.Id, name: values.Text }),
  });

  const loaded = event().payload(schemas.User).delivery("at-least-once");
  const events = lookup.events({ UserLoaded: loaded });

  const getUser = operation()
    .role("detail")
    .input({ id: values.Id })
    .output(schemas.User)
    .requires(policies.CurrentTenant)
    .scope(
      {
        target: schemas.User.field("name"),
        source: { policy: policies.CurrentTenant, name: "name" },
      },
      {
        target: schemas.User.field("id"),
        source: { policy: policies.CurrentTenant, name: "id" },
      },
    )
    .failures(failures.NotFound)
    .emits(events.UserLoaded);
  getUser.facets({
    http: http("GET", "/users/{id}")
      .input(getUser.in.id, httpPath())
      .output(getUser.out, respond(200))
      .failure(failures.NotFound, 404),
  });
  const listUsers = operation()
    .role("list")
    .input(schemas.UserQuery)
    .output(schemas.User);
  listUsers.facets({
    http: http("GET", "/users")
      .input(listUsers.in, queryObject())
      .output(listUsers.out, respond(200)),
  });

  const operations = {
    ...lookup.operations({ GetUser: getUser }),
    ...core.operations({
      ListUsers: listUsers,
      UpdateUser: operation().input(schemas.UpdateUser).output(schemas.User),
      Refresh: operation(),
    }),
  };

  const flow = workflow().inputs(values.Id).outputs(schemas.User);
  const load = operationStep(operations.GetUser).input(0, flow.input(0));
  flow.steps({ load }).start("load").bindOutput(0, load.output(0));
  const workflows = lookup.workflows({ GetUserFlow: flow });

  loaded.listeners(operations.GetUser, workflows.GetUserFlow);

  const surfaces = core.surfaces({
    Web: surface.web(),
    Mobile: surface.mobile(),
  });

  const userView = view()
    .contexts({ userId: values.Id, user: schemas.User })
    .parts({
      details: part.present(outputFrom(operations.GetUser.out, ["id", "name"])),
      edit: part.collect(
        inputFrom(operations.UpdateUser.in, ["name"], { id: "userId" }),
      ),
      refresh: part.invoke(operations.Refresh),
      reload: part.invoke(operations.GetUser, { id: "userId" }),
    })
    .presentations({ web: surfaces.Web, mobile: surfaces.Mobile });
  const _views = lookup.views({ UserView: userView });

  return recordsFromState(
    dryv.app({ name: "behavior" }).groups(core).snapshot(),
    "/authoring/behavior.ts",
  );
}

describe("finalized behavior mapping", () => {
  test("lowers named operation input fields and operation-owned HTTP facets", () => {
    const operationRecord = records().find(
      (record) => record.kind === "operation" && record.name === "core.GetUser",
    );

    expect(operationRecord?.value).toEqual(
      expect.objectContaining({
        role: "detail",
        input: {
          fields: [
            { name: "id", value: { $ref: "#/properties/primitives/core.Id" } },
          ],
        },
        output: { value: { $ref: "#/schemas/core.User" } },
        facets: {
          http: {
            method: "GET",
            path: "/users/{id}",
            inputs: [
              {
                port: {
                  $ref: "#/operations/core.GetUser",
                  direction: "input",
                  field: "id",
                },
                source: { kind: "path", name: "id" },
              },
            ],
            outputs: [
              {
                port: {
                  $ref: "#/operations/core.GetUser",
                  direction: "output",
                },
                response: {
                  status: 200,
                  representations: [{ kind: "json" }],
                },
              },
            ],
            failures: [
              {
                failure: { $ref: "#/failures/core.NotFound" },
                status: 404,
              },
            ],
          },
        },
      }),
    );
  });

  test("lowers policy-provided scope bindings in canonical order", () => {
    const operationRecord = records().find(
      (record) => record.kind === "operation" && record.name === "core.GetUser",
    );
    expect(operationRecord?.value).toMatchObject({
      scope: {
        bindings: [
          {
            target: { $ref: "#/schemas/core.User", field: "id" },
            source: {
              policy: { $ref: "#/policies/core.CurrentTenant" },
              name: "id",
            },
          },
          {
            target: { $ref: "#/schemas/core.User", field: "name" },
            source: {
              policy: { $ref: "#/policies/core.CurrentTenant" },
              name: "name",
            },
          },
        ],
      },
    });
    const unscoped = records().find(
      (record) => record.kind === "operation" && record.name === "core.Refresh",
    );
    expect(unscoped?.value).not.toHaveProperty("scope");
  });

  test("lowers whole query-object HTTP input bindings", () => {
    const operationRecord = records().find(
      (record) =>
        record.kind === "operation" && record.name === "core.ListUsers",
    );

    expect(operationRecord?.value).toEqual(
      expect.objectContaining({
        input: { schema: { $ref: "#/schemas/core.UserQuery" } },
        facets: {
          http: expect.objectContaining({
            inputs: [
              {
                port: {
                  $ref: "#/operations/core.ListUsers",
                  direction: "input",
                },
                source: { kind: "query-object" },
              },
            ],
          }),
        },
      }),
    );
  });

  test("lowers event-owned operation and workflow listeners", () => {
    const eventRecord = records().find(
      (record) => record.kind === "event" && record.name === "core.UserLoaded",
    );
    expect(eventRecord?.value).toEqual(
      expect.objectContaining({
        payload: { $ref: "#/schemas/core.User" },
        listeners: [
          {
            kind: "operation",
            operation: { $ref: "#/operations/core.GetUser" },
          },
          {
            kind: "workflow",
            workflow: { $ref: "#/workflows/core.GetUserFlow" },
          },
        ],
      }),
    );
  });

  test("lowers workflow value flow through positional semantic refs", () => {
    const workflowRecord = records().find(
      (record) =>
        record.kind === "workflow" && record.name === "core.GetUserFlow",
    );

    expect(workflowRecord?.value).toEqual(
      expect.objectContaining({
        inputs: [{ value: { $ref: "#/properties/primitives/core.Id" } }],
        outputs: [{ value: { $ref: "#/schemas/core.User" } }],
        output_bindings: [
          {
            target: {
              $ref: "#/workflows/core.GetUserFlow",
              direction: "output",
              index: 0,
            },
            source: {
              kind: "step-output",
              step: { $ref: "#/workflows/core.GetUserFlow", step: "load" },
              index: 0,
            },
          },
        ],
        start: { $ref: "#/workflows/core.GetUserFlow", step: "load" },
        steps: {
          load: {
            kind: "operation",
            operation: { $ref: "#/operations/core.GetUser" },
            inputs: [
              {
                target: 0,
                source: {
                  kind: "workflow-input",
                  port: {
                    $ref: "#/workflows/core.GetUserFlow",
                    direction: "input",
                    index: 0,
                  },
                },
              },
            ],
          },
        },
      }),
    );
  });

  test("lowers view context, flat parts, selectors, and presentations", () => {
    const viewRecord = records().find(
      (record) => record.kind === "view" && record.name === "core.UserView",
    );

    expect(viewRecord?.value).toEqual({
      group: { $ref: "#/groups/core" },
      feature: { $ref: "#/features/core.UserLookup" },
      context: {
        user: { $ref: "#/schemas/core.User" },
        userId: { $ref: "#/properties/primitives/core.Id" },
      },
      part_order: ["details", "edit", "refresh", "reload"],
      parts: {
        details: {
          kind: "present",
          source: {
            port: {
              $ref: "#/operations/core.GetUser",
              direction: "output",
            },
            select: [["id"], ["name"]],
          },
        },
        edit: {
          kind: "collect",
          target: {
            port: {
              $ref: "#/operations/core.UpdateUser",
              direction: "input",
            },
            collect: [["name"]],
            context: [
              {
                path: ["id"],
                source: {
                  $ref: "#/views/core.UserView",
                  context: "userId",
                },
              },
            ],
          },
        },
        refresh: {
          kind: "invoke",
          operation: { $ref: "#/operations/core.Refresh" },
        },
        reload: {
          kind: "invoke",
          operation: { $ref: "#/operations/core.GetUser" },
          context: [
            {
              target: {
                $ref: "#/operations/core.GetUser",
                direction: "input",
                field: "id",
              },
              source: {
                $ref: "#/views/core.UserView",
                context: "userId",
              },
            },
          ],
        },
      },
      presentations: {
        mobile: { surface: { $ref: "#/surfaces/core.Mobile" } },
        web: { surface: { $ref: "#/surfaces/core.Web" } },
      },
    });
  });

  test("lowers feature ownership onto declarations, never onto the feature", () => {
    const all = records();
    const find = (kind: string, name: string) =>
      all.find((record) => record.kind === kind && record.name === name);
    const owner = { $ref: "#/features/core.UserLookup" };

    expect(find("feature", "core.UserLookup")?.value).toEqual({
      group: { $ref: "#/groups/core" },
    });
    for (const [kind, name] of [
      ["property-primitive", "core.Id"],
      ["schema", "core.User"],
      ["failure", "core.NotFound"],
      ["operation", "core.GetUser"],
      ["event", "core.UserLoaded"],
      ["workflow", "core.GetUserFlow"],
      ["view", "core.UserView"],
    ] as const) {
      expect(find(kind, name)?.value).toEqual(
        expect.objectContaining({
          group: { $ref: "#/groups/core" },
          feature: owner,
        }),
      );
    }
    for (const [kind, name] of [
      ["property-primitive", "core.Text"],
      ["schema", "core.UpdateUser"],
      ["operation", "core.ListUsers"],
    ] as const) {
      expect(find(kind, name)?.value).toEqual(
        expect.objectContaining({ group: { $ref: "#/groups/core" } }),
      );
      expect(find(kind, name)?.value).not.toHaveProperty("feature");
    }
    expect(find("group", "core")?.value).not.toHaveProperty("features");

    const appRecord = records().find(
      (record) => record.kind === "application" && record.name === "behavior",
    );
    expect(appRecord?.value).not.toHaveProperty("features");
    expect(appRecord?.value).not.toHaveProperty("presentations");
  });
});
