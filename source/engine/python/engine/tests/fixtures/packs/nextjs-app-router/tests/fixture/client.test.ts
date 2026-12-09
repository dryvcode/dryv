import { afterAll, beforeAll, expect, test } from "bun:test";

let receivedPath = "";
const server = Bun.serve({
  port: 0,
  fetch(request) {
    receivedPath = new URL(request.url).pathname;
    return Response.json({ path: receivedPath });
  },
});

process.env.NEXT_PUBLIC_DRYV_API_URL = `http://127.0.0.1:${server.port}`;
const { getUser } = await import("./out/lib/operations.ts");

afterAll(() => server.stop());

test("path-bound operation clients encode values and reach the declared route", async () => {
  const result = await getUser("person / one");

  expect(receivedPath).toBe("/api/users/person%20%2F%20one");
  expect(result).toEqual({ path: "/api/users/person%20%2F%20one" });
});
