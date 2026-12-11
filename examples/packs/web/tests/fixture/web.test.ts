import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { z } from "zod";
import {
  createProduct,
  deleteProduct,
  getProduct,
  listProducts,
  renameProduct,
  ResponseShapeError,
  type ClientOptions,
} from "#root/_generated/web/client/index.ts";
import {
  CategorySchema,
  CodeSchema,
  EitherSchema,
  MarkerSchema,
  NotesSchema,
  PageSchema,
  PriceSchema,
  ProductPageSchema,
  ProductSchema,
  RangeSchema,
  SidesSchema,
  SumSchema,
  type Category,
} from "#root/_generated/web/schemas/index.ts";

const ID = "3f2b8c1e-9a4d-4e57-8b21-6c0d5a7e9f10";
const product = {
  product_id: ID,
  displayName: "Lamp",
  price: 12.5,
  note: null,
};

const accepts = (schema: z.ZodType, value: unknown) =>
  schema.safeParse(value).success;

describe("schemas", () => {
  test("keys are the authored names", () => {
    expect(accepts(ProductSchema, product)).toBe(true);
    const { displayName, ...rest } = product;
    expect(accepts(ProductSchema, { ...rest, display_name: displayName })).toBe(
      false,
    );
  });

  test("defaults are filled in", () => {
    expect(ProductSchema.parse(product)).toMatchObject({
      colour: "red",
      active: false,
    });
  });

  test("unknown fields are rejected at every level", () => {
    expect(accepts(ProductSchema, { ...product, surprise: 1 })).toBe(false);
    expect(
      accepts(ProductSchema, {
        ...product,
        contact: { email: "a@b.co", surprise: 1 },
      }),
    ).toBe(false);
    expect(accepts(PageSchema(z.string()), { items: [], total: 0, x: 1 })).toBe(
      false,
    );
  });

  test("optional and nullable are independent", () => {
    const { note: _, ...withoutNote } = product;
    expect(accepts(ProductSchema, withoutNote)).toBe(false);
    expect(accepts(ProductSchema, { ...product, subtitle: null })).toBe(false);
    expect(accepts(ProductSchema, product)).toBe(true);
  });

  test("every pattern rule and the format are enforced", () => {
    expect(accepts(CodeSchema, "ab-12-x")).toBe(true);
    for (const bad of [
      "ab-ab-x", // match: needs a digit, allow: needs two
      "cd-12-x", // starts
      "ab-12-z", // ends
      "ab-1-2-x", // allow
      "ab-12zz-x", // deny
      "ab-12_-x", // format slug
      `ab-12${"a".repeat(30)}-x`, // length
    ]) {
      expect([bad, accepts(CodeSchema, bad)]).toEqual([bad, false]);
    }
  });

  test("decimal precision and scale", () => {
    expect(accepts(PriceSchema, 9999.99)).toBe(true);
    expect(accepts(PriceSchema, 1.234)).toBe(false);
    expect(accepts(PriceSchema, 1234567)).toBe(false);
  });

  test("literals, temporal values, records and tuples keep their types", () => {
    expect(accepts(MarkerSchema, 'say "hi" \\ bye')).toBe(true);
    const full = {
      ...product,
      version: 2,
      released: "2026-01-31",
      updated_at: "2026-01-31T10:00:00Z",
      lead_time: "P3DT4H",
      stock: { shed: 3 },
      aliases: { en: ["lamp"] },
      location: [1.5, "Shelf"],
      tags: ["a"],
    };
    expect(accepts(ProductSchema, full)).toBe(true);
    for (const [key, value] of Object.entries({
      version: 3,
      released: "31/01/2026",
      updated_at: "2026-01-31T10:00:00",
      lead_time: "3 days",
      stock: { shed: -1 },
      aliases: { en: [1] },
      location: [1.5, ""],
      tags: ["a", "b", "c", "d"],
    })) {
      const result = accepts(ProductSchema, { ...full, [key]: value });
      expect([key, result]).toEqual([key, false]);
    }
  });

  test("nullable element types", () => {
    expect(accepts(NotesSchema, { a: null, b: "x" })).toBe(true);
    expect(accepts(NotesSchema, { a: 1 })).toBe(false);
  });

  test("generic applications validate their items", () => {
    expect(accepts(ProductPageSchema, { items: [product], total: 1 })).toBe(
      true,
    );
    expect(accepts(ProductPageSchema, { items: [{}], total: 1 })).toBe(false);
  });

  test("a recursive schema parses, and its type is not any", () => {
    const tree: Category = {
      title: "Root",
      children: [{ title: "Leaf", children: [], parent: null }],
    };
    expect(CategorySchema.parse(tree)).toEqual(tree);
    expect(
      accepts(CategorySchema, { title: "Root", children: [{ title: "" }] }),
    ).toBe(false);
    // @ts-expect-error a child must be a category
    const wrong: Category = { title: "Root", children: [1] };
    expect(accepts(CategorySchema, wrong)).toBe(false);
  });

  test("invariants are enforced with their message", () => {
    expect(accepts(RangeSchema, { minQuantity: 1, maxQuantity: 2 })).toBe(true);
    expect(accepts(RangeSchema, { minQuantity: 1 })).toBe(true);
    const result = RangeSchema.safeParse({ minQuantity: 3, maxQuantity: 2 });
    expect(result.error?.issues[0]?.message).toBe(
      "The minimum must not exceed the maximum.",
    );
  });
});

describe("invariant forms", () => {
  test("any of several comparisons", () => {
    expect(accepts(EitherSchema, { a: 0, b: 1 })).toBe(true);
    expect(accepts(EitherSchema, { a: 0, b: 0 })).toBe(false);
  });

  test("all comparisons, including arithmetic", () => {
    expect(accepts(SumSchema, { a: 1, b: 2, total: 3 })).toBe(true);
    expect(accepts(SumSchema, { a: 1, b: 2, total: 4 })).toBe(false);
    expect(accepts(SumSchema, { a: 40, b: 20, total: 60 })).toBe(false);
  });

  test("any of several groups", () => {
    expect(accepts(SidesSchema, { a: 1, b: 0 })).toBe(true);
    expect(accepts(SidesSchema, { a: 0, b: 1 })).toBe(true);
    expect(accepts(SidesSchema, { a: 1, b: 1 })).toBe(false);
    expect(accepts(SidesSchema, { a: 0, b: 0 })).toBe(false);
  });
});

interface Seen {
  method: string;
  url: string;
  headers: Headers;
  body: string;
}

describe("client against a stub server", () => {
  const seen: Seen[] = [];
  let reply: () => Response = () => Response.json(product);
  let server: ReturnType<typeof Bun.serve>;
  let client: ClientOptions;

  beforeAll(() => {
    server = Bun.serve({
      port: 0,
      async fetch(request) {
        seen.push({
          method: request.method,
          url: request.url.replace(/^http:\/\/[^/]+/, ""),
          headers: request.headers,
          body: await request.text(),
        });
        return reply();
      },
    });
    client = {
      baseUrl: `http://127.0.0.1:${server.port}/`,
      headers: { Authorization: "Bearer token" },
    };
  });
  afterAll(() => server.stop(true));

  test("path parameters are encoded and headers sent", async () => {
    reply = () => Response.json(product);
    const result = await getProduct(client, {
      product_id: "a/b c",
      trace_id: "t1",
    });
    expect(result.ok && result.data.displayName).toBe("Lamp");
    expect(seen.at(-1)?.url).toBe("/api/products/a%2Fb%20c");
    expect(seen.at(-1)?.headers.get("authorization")).toBe("Bearer token");
    expect(seen.at(-1)?.headers.get("x-trace-id")).toBe("t1");
  });

  test("query parameters are serialised", async () => {
    reply = () => Response.json({ items: [product], total: 1 });
    const result = await listProducts(client, {
      search_text: "a&b",
      colour: "blue",
    });
    expect(result.ok && result.data.total).toBe(1);
    expect(seen.at(-1)?.url).toBe(
      "/api/products?search_text=a%26b&colour=blue",
    );
  });

  test("the body is sent with the authored names", async () => {
    reply = () => Response.json(product, { status: 201 });
    const result = await createProduct(client, {
      display_name: "Lamp",
      price: 1,
    });
    expect(result.ok && result.status).toBe(201);
    expect(seen.at(-1)?.method).toBe("POST");
    expect(seen.at(-1)?.headers.get("content-type")).toBe("application/json");
    expect(JSON.parse(seen.at(-1)?.body ?? "")).toEqual({
      display_name: "Lamp",
      price: 1,
    });
  });

  test("a field bound to the body is sent by name", async () => {
    reply = () => new Response(null, { status: 204 });
    await renameProduct(client, { product_id: ID, newName: "Desk" });
    expect(seen.at(-1)?.url).toBe(`/api/products/${ID}`);
    expect(JSON.parse(seen.at(-1)?.body ?? "")).toEqual({ newName: "Desk" });
  });

  test("a declared failure is a typed error", async () => {
    const detail = { code: "product_not_found", message: "gone" };
    reply = () => Response.json({ detail }, { status: 404 });
    const result = await getProduct(client, { product_id: ID, trace_id: "t" });
    expect(result).toEqual({
      ok: false,
      error: {
        kind: "failure",
        failure: "product_not_found",
        status: 404,
        body: { detail },
      },
    });
  });

  // A declared status alone is not enough: only the failure's code identifies it.
  test.each([
    ["another code", { detail: { code: "something_else" } }],
    ["a validation list", { detail: [{ msg: "Field required" }] }],
    ["plain text", { detail: "Not Found" }],
  ])("a declared status with %s is an http error", async (_, body) => {
    reply = () => Response.json(body, { status: 404 });
    const result = await getProduct(client, { product_id: ID, trace_id: "t" });
    expect(result).toEqual({
      ok: false,
      error: { kind: "http", status: 404, body },
    });
  });

  test("an undeclared status is an http error", async () => {
    reply = () => new Response("no", { status: 401 });
    const result = await getProduct(client, { product_id: ID, trace_id: "t" });
    expect(result).toEqual({
      ok: false,
      error: { kind: "http", status: 401, body: "no" },
    });
  });

  test("an operation without output accepts an empty response", async () => {
    reply = () => new Response(null, { status: 204 });
    const result = await deleteProduct(
      { ...client, headers: async () => ({ Authorization: "Bearer later" }) },
      { product_id: ID },
    );
    expect(result.ok).toBe(true);
    expect(seen.at(-1)?.headers.get("authorization")).toBe("Bearer later");
  });

  test("a response that breaks the contract throws", async () => {
    reply = () => Response.json({ ...product, surprise: 1 });
    await expect(
      getProduct(client, { product_id: ID, trace_id: "t" }),
    ).rejects.toBeInstanceOf(ResponseShapeError);
  });
});
