import { expect, test } from "bun:test";

import { drain } from "#root/src/server/transport/stdio.js";

function request(id: number, op: string, body: string): Buffer {
  const data = Buffer.from(body);
  return Buffer.concat([
    Buffer.from(`REQ ${id} ${op} ${data.length}\n`),
    data,
    Buffer.from("\n"),
  ]);
}

test("info is answered in a frame", () => {
  const out: Buffer[] = [];
  const rest = drain(request(1, "info", ""), (c) => out.push(c));
  expect(rest.length).toBe(0);
  const text = Buffer.concat(out).toString();
  expect(text.startsWith("RES 1 ok ")).toBe(true);
  expect(text).toContain('"name":"handlebars"');
});

test("a partial request is kept and a bad one is an err frame", () => {
  const out: Buffer[] = [];
  const whole = request(2, "analysis", "{}");
  const rest = drain(whole.subarray(0, whole.length - 3), (c) => out.push(c));
  expect(out.length).toBe(0);
  drain(Buffer.concat([rest, whole.subarray(whole.length - 3)]), (c) =>
    out.push(c),
  );
  expect(Buffer.concat(out).toString().startsWith("RES 2 err ")).toBe(true);
});

test("an unknown op is an err frame", () => {
  const out: Buffer[] = [];
  drain(request(3, "nope", ""), (c) => out.push(c));
  expect(Buffer.concat(out).toString()).toContain("RES 3 err");
});
