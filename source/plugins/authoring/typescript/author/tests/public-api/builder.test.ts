import { describe, expect, test } from "bun:test";

import {
  self,
  storage,
  context,
  dryv,
  expression,
  field,
  property,
  schema,
  value,
  when,
} from "#root/src/index";

const N = dryv.group({ name: "t" }).properties({ N: property.number() }).N;
const Unit = schema({
  scale: field(N),
  a: field(N),
  b: field(N),
  until: field(N).optional().nullable(),
  from: field(N),
});

const state = (e: { toState(): { value: unknown } }) => e.toState().value;

describe("operand builder lowers to the existing IR", () => {
  test("comparison matches the hand-written form", () => {
    expect(state(Unit.check((v) => v.scale.gt(0)))).toEqual(
      state(expression.greaterThan(context("value", "scale"), value(0))),
    );
  });
  test("field to field and custom context", () => {
    expect(state(Unit.check((v) => v.a.ne(v.b), "unit"))).toEqual(
      state(expression.notEqual(context("unit", "a"), context("unit", "b"))),
    );
  });
  test("isNull / isNotNull use a null literal comparison", () => {
    expect(state(Unit.check((v) => v.until.isNull()))).toEqual({
      operator: "equal",
      left: { context: "value", path: ["until"] },
      right: { value: null },
    });
  });
  test("in, between, implies, any", () => {
    expect(state(Unit.check((v) => v.a.in([1, 2])))).toEqual({
      operator: "or",
      values: [
        {
          operator: "equal",
          left: { context: "value", path: ["a"] },
          right: { value: 1 },
        },
        {
          operator: "equal",
          left: { context: "value", path: ["a"] },
          right: { value: 2 },
        },
      ],
    });
    expect(
      (state(Unit.check((v) => v.a.between(1, 5))) as { operator: string })
        .operator,
    ).toBe("and");
    expect(
      (
        state(Unit.check((v) => v.a.gt(1).implies(v.b.gt(1)))) as {
          operator: string;
        }
      ).operator,
    ).toBe("or");
    expect(
      (
        state(
          Unit.check((v) => when.any(v.until.isNull(), v.from.lt(v.until))),
        ) as { operator: string }
      ).operator,
    ).toBe("or");
  });
  test("group helpers", () => {
    const one = state(Unit.check((v) => when.exactlyOne(v.a, v.b))) as {
      operator: string;
      values: unknown[];
    };
    expect(one.operator).toBe("or");
    expect(one.values).toHaveLength(2);
    expect(() => Unit.check((v) => when.allOrNone(v.a))).toThrow();
  });

  test("rule registers the expression and attaches the invariant", () => {
    const g = dryv.group({ name: "rules" });
    const n = g.properties({ N: property.number() }).N;
    const S = schema({ x: field(n), y: field(n) }).rule(g, "XBelowY", (v) =>
      v.x.lt(v.y),
    );
    g.schemas({ S });
    const snap = dryv.app({ name: "a" }).groups(g).snapshot();
    expect(snap.expressions.rules?.XBelowY?.value).toEqual({
      operator: "less-than",
      left: { context: "value", path: ["x"] },
      right: { context: "value", path: ["y"] },
    });
    expect(snap.schemas.rules?.S?.invariants?.[0]?.name).toBe("XBelowY");
  });

  test("self() resolves a relation target to the owning schema field", () => {
    const g = dryv.group({ name: "selfrel" });
    const id = g.properties({ Id: property.string.uuid() }).Id;
    const Node = schema({
      id: field(id),
      parent_id: field(id)
        .optional()
        .nullable()
        .relation({ target: self("id"), cardinality: "many-to-one" }),
    });
    g.schemas({ Node });
    const snap = dryv.app({ name: "a" }).groups(g).snapshot();
    const rel = snap.schemas.selfrel?.Node?.fields.parent_id?.relation;
    expect(rel?.target.field).toBe("id");
    expect(rel?.target.schema).toEqual(Node.ref());
  });

  test("deferredRelation is carried as field state without a relation", () => {
    const g = dryv.group({ name: "deferred" });
    const id = g.properties({ Id: property.string.uuid() }).Id;
    const Row = schema({
      id: field(id),
      later_id: field(id).deferredRelation({
        to: "future.Thing.id",
        reason: "Future contract",
      }),
    });
    g.schemas({ Row });
    const snap = dryv.app({ name: "a" }).groups(g).snapshot();
    const later = snap.schemas.deferred?.Row?.fields.later_id;
    expect(later?.deferredRelation).toEqual({
      target: "future.Thing.id",
      reason: "Future contract",
    });
    expect(later?.relation).toBeUndefined();
  });

  test("storage constraints keep their kind-specific shape", () => {
    const s = storage("t")
      .acyclic("A", { field: "p" })
      .sameAs("B", { field: "p", match: ["s"] })
      .toState();
    expect(s.constraints).toEqual([
      { name: "A", kind: "acyclic", field: "p" },
      { name: "B", kind: "same-as", field: "p", match: ["s"] },
    ]);
    expect(() => storage("t").sameAs("B", { field: "p", match: [] })).toThrow();
  });
});
