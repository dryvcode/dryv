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
  view,
} from "#root/src/index";

describe("canonical interaction authoring", () => {
  test("authors context, flat parts, and view-owned presentations", () => {
    const commerce = dryv.group({ name: "commerce" });
    const values = commerce.properties({
      OrderId: property.string.uuid(),
      Text: property.string(),
    });
    const schemas = commerce.schemas({
      Order: schema({ id: field(values.OrderId), status: field(values.Text) }),
      UpdateOrder: schema({
        orderId: field(values.OrderId),
        name: field(values.Text),
        notes: field(values.Text).optional(),
      }),
    });
    const operations = commerce.operations({
      GetOrder: operation().output(schemas.Order),
      UpdateOrder: operation().input(schemas.UpdateOrder).output(schemas.Order),
      CancelOrder: operation().input({ orderId: values.OrderId }),
      RefreshOrder: operation(),
    });
    const surfaces = commerce.surfaces({
      Web: surface.web(),
      Mobile: surface.mobile(),
    });

    const detail = view()
      .context("orderId", values.OrderId)
      .contexts({ order: schemas.Order })
      .part(
        "details",
        part.present(outputFrom(operations.GetOrder.out, ["id", "status"])),
      )
      .parts({
        edit: part.collect(
          inputFrom(operations.UpdateOrder.in, ["name", "notes"], {
            orderId: "orderId",
          }),
        ),
        cancel: part.invoke(operations.CancelOrder, { orderId: "orderId" }),
        refresh: part.invoke(operations.RefreshOrder),
      })
      .presentation("web", surfaces.Web)
      .presentations({ mobile: surfaces.Mobile });

    commerce.views({ OrderDetail: detail });
    const state = dryv.app({ name: "interaction" }).groups(commerce).snapshot();
    const authored = state.views.commerce?.OrderDetail;

    expect(authored?.context).toEqual({
      order: schemas.Order.ref(),
      orderId: values.OrderId.ref(),
    });
    expect(authored?.parts.details).toEqual({
      kind: "present",
      source: {
        port: operations.GetOrder.out.toState(),
        select: ["id", "status"],
      },
    });
    expect(authored?.parts.edit).toEqual({
      kind: "collect",
      target: {
        port: operations.UpdateOrder.in.toState(),
        collect: ["name", "notes"],
        context: [{ path: "orderId", context: "orderId" }],
      },
    });
    expect(authored?.parts.cancel).toEqual({
      kind: "invoke",
      operation: operations.CancelOrder.ref(),
      context: [
        {
          target: operations.CancelOrder.in.orderId.toState(),
          context: "orderId",
        },
      ],
    });
    expect(authored?.parts.refresh).toEqual({
      kind: "invoke",
      operation: operations.RefreshOrder.ref(),
    });
    expect(authored?.presentations).toEqual({
      mobile: { surface: surfaces.Mobile.ref() },
      web: { surface: surfaces.Web.ref() },
    });
  });

  test("authors a present part whose operation input comes from view context", () => {
    const commerce = dryv.group({ name: "commerce" });
    const values = commerce.properties({ OrderId: property.string.uuid() });
    const schemas = commerce.schemas({
      Order: schema({ id: field(values.OrderId) }),
    });
    const operations = commerce.operations({
      FindOrder: operation()
        .input({ orderId: values.OrderId })
        .output(schemas.Order),
    });

    const detail = view()
      .context("orderId", values.OrderId)
      .part(
        "found",
        part
          .present(outputFrom(operations.FindOrder.out))
          .context({ orderId: "orderId" }),
      );
    commerce.views({ OrderDetail: detail });
    const state = dryv.app({ name: "interaction" }).groups(commerce).snapshot();

    expect(state.views.commerce?.OrderDetail?.parts.found).toEqual({
      kind: "present",
      source: { port: operations.FindOrder.out.toState() },
      context: [
        {
          target: operations.FindOrder.in.orderId.toState(),
          context: "orderId",
        },
      ],
    });
  });

  test("rejects a present context binding to an unknown view context", () => {
    const commerce = dryv.group({ name: "commerce" });
    const values = commerce.properties({ OrderId: property.string.uuid() });
    const schemas = commerce.schemas({
      Order: schema({ id: field(values.OrderId) }),
    });
    const operations = commerce.operations({
      FindOrder: operation()
        .input({ orderId: values.OrderId })
        .output(schemas.Order),
    });
    const detail = view().part(
      "found",
      part
        .present(outputFrom(operations.FindOrder.out))
        .context({ orderId: "missing" }),
    );
    commerce.views({ OrderDetail: detail });

    expect(() =>
      dryv.app({ name: "interaction" }).groups(commerce).snapshot(),
    ).toThrow("unknown view context: missing");
  });

  test("rejects malformed paths and unknown context names", () => {
    const core = dryv.group({ name: "core" });
    const values = core.properties({ Id: property.string.uuid() });
    const operations = core.operations({
      Read: operation().output(values.Id),
      Write: operation().input({ id: values.Id }),
    });

    expect(() => outputFrom(operations.Read.out, ["bad..path"])).toThrow(
      "empty path segments",
    );
    expect(() =>
      inputFrom(operations.Write.in.id, undefined, { id: "id" }),
    ).toThrow("require explicit collected paths");

    const invalid = view().part(
      "write",
      part.collect(
        inputFrom(operations.Write.in.id, ["value"], {
          value: "missing",
        }),
      ),
    );
    core.views({ Invalid: invalid });
    expect(() => dryv.app({ name: "invalid" }).groups(core).snapshot()).toThrow(
      "unknown view context: missing",
    );
  });
});
