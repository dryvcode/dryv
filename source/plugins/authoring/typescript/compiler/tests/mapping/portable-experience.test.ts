import { describe, expect, test } from "bun:test";
import {
  dryv,
  field,
  inputFrom,
  operation,
  outputFrom,
  part,
  property,
  schema,
  surface,
  theme,
  themeMode,
  token,
  view,
} from "@dryvcode/author";

import { recordsFromState } from "#/mapping/document";

describe("portable experience", () => {
  test("lowers a present part's operation input bindings to View context", () => {
    const core = dryv.group({ name: "core" });
    const values = core.properties({ OrderId: property.string.uuid() });
    const models = core.schemas({
      Order: schema({ id: field(values.OrderId) }),
    });
    const operations = core.operations({
      FindOrder: operation()
        .input({ orderId: values.OrderId })
        .output(models.Order),
    });
    const surfaces = core.surfaces({ Web: surface.web() });
    const views = core.views({
      Detail: view()
        .context("orderId", values.OrderId)
        .parts({
          found: part
            .present(outputFrom(operations.FindOrder.out))
            .context({ orderId: "orderId" }),
        })
        .presentation("web", surfaces.Web),
    });
    const app = dryv
      .app({ name: "present-context" })
      .groups(core)
      .surfaces(surfaces.Web)
      .destination("detail", views.Detail);

    const records = recordsFromState(app.snapshot(), "/present.ts");
    const byName = new Map(
      records.map((record) => [record.name, record.value]),
    );

    expect(byName.get("core.Detail")).toMatchObject({
      parts: {
        found: {
          kind: "present",
          context: [
            {
              target: {
                $ref: "#/operations/core.FindOrder",
                direction: "input",
                field: "orderId",
              },
              source: { $ref: "#/views/core.Detail", context: "orderId" },
            },
          ],
        },
      },
    });
  });

  test("lowers UI intent, navigation and theme meaning", () => {
    const core = dryv.group({ name: "core" });
    const values = core.properties({ Text: property.string() });
    const models = core.schemas({ User: schema({ name: field(values.Text) }) });
    const createUser = operation().input(models.User).output(models.User);
    const operations = core.operations({
      CreateUser: createUser,
      OpenCreate: operation(),
    });
    const surfaces = core.surfaces({ Web: surface.web() });
    const createViews = core.views({
      Create: view()
        .parts({
          form: part.collect(inputFrom(createUser.in)).flow("overlay"),
        })
        .presentation("web", surfaces.Web),
    });
    const listViews = core.views({
      List: view()
        .parts({
          users: part.present(outputFrom(createUser.out)).collection("table"),
          create: part.invoke(operations.OpenCreate).emphasis("primary"),
        })
        .presentation("web", surfaces.Web, {
          layout: "master-detail",
          peers: [createViews.Create],
        }),
    });
    const themes = core.themes({
      Brand: theme(
        {
          ink: token.color("#10201a"),
          paper: token.color("#f7fbf9"),
          inkAlias: token.alias("color", "ink"),
        },
        {
          "content.primary": "inkAlias",
          "surface.background": "paper",
        },
        {
          dark: themeMode(
            { "surface.background": "ink" },
            { color_scheme: "dark" },
          ),
        },
      ),
    });
    const app = dryv
      .app({ name: "portable-experience" })
      .groups(core)
      .surfaces(surfaces.Web)
      .theme(themes.Brand)
      .destination("users", listViews.List)
      .destination("create", createViews.Create, { presentation: "web" })
      .transition("create-user", "users", "create", {
        operation: operations.OpenCreate,
        kind: "overlay",
      });

    const records = recordsFromState(app.snapshot(), "/portable.ts");
    const byName = new Map(
      records.map((record) => [record.name, record.value]),
    );

    expect(byName.get("core.Brand")).toEqual({
      group: { $ref: "#/groups/core" },
      tokens: {
        ink: { kind: "color", value: "#10201a" },
        inkAlias: { kind: "color", value: { token: "ink" } },
        paper: { kind: "color", value: "#f7fbf9" },
      },
      roles: {
        "content.primary": { token: "inkAlias" },
        "surface.background": { token: "paper" },
      },
      modes: {
        dark: {
          color_scheme: "dark",
          roles: { "surface.background": { token: "ink" } },
        },
      },
    });
    expect(byName.get("core.List")).toMatchObject({
      parts: {
        users: { kind: "present", collection: "table" },
        create: { kind: "invoke", emphasis: "primary" },
      },
      presentations: {
        web: {
          layout: "master-detail",
          peers: [{ $ref: "#/views/core.Create" }],
        },
      },
    });
    expect(byName.get("portable-experience")).toMatchObject({
      theme: { $ref: "#/themes/core.Brand" },
      destinations: {
        users: { view: { $ref: "#/views/core.List" } },
        create: {
          view: { $ref: "#/views/core.Create" },
          presentation: "web",
        },
      },
      transitions: {
        "create-user": {
          from: "users",
          to: "create",
          kind: "overlay",
        },
      },
    });
  });
});
