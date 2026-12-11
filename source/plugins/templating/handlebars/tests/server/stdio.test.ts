import { fileURLToPath } from "node:url";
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

// Bound the writer too: a broken parser must fail this test rather than hang the suite.
test.each(["NaN", "nope", "-1", "0.5", "Infinity", "9007199254740992"])(
  "rejects invalid byte count %s before writing a response",
  (count) => {
    let writes = 0;
    expect(() =>
      drain(Buffer.from(`REQ 1 info ${count}\n\n`), () => {
        if (++writes > 2) throw new Error("parser did not consume input");
      }),
    ).toThrow("invalid request byte count");
    expect(writes).toBe(0);
  },
);

test("rejects a wrong terminator without consuming the next frame", () => {
  const out: Buffer[] = [];
  expect(() =>
    drain(
      Buffer.concat([Buffer.from("REQ 1 info 0\nX"), request(2, "info", "")]),
      (c) => out.push(c),
    ),
  ).toThrow("request body must end with a newline");
  expect(out).toHaveLength(0);
});

test("handles UTF-8 byte counts and consecutive requests across chunks", () => {
  const out: Buffer[] = [];
  const whole = Buffer.concat([
    request(1, "info", "雪"),
    request(2, "info", ""),
  ]);
  const split = whole.indexOf(Buffer.from("雪")) + 1;
  const rest = drain(whole.subarray(0, split), (c) => out.push(c));
  expect(out).toHaveLength(0);
  expect(
    drain(Buffer.concat([rest, whole.subarray(split)]), (c) => out.push(c)),
  ).toHaveLength(0);
  expect(out.map((c) => c.toString().split("\n")[0])).toEqual([
    expect.stringMatching(/^RES 1 ok /),
    expect.stringMatching(/^RES 2 ok /),
  ]);
});

test.each(["REQ", "REQ 1 info 3\nab", "REQ 1 info 0\n"])(
  "the process rejects a truncated frame at EOF: %s",
  async (input) => {
    const child = Bun.spawn(
      [
        "bun",
        fileURLToPath(new URL("../../bin/dryv-handlebars.ts", import.meta.url)),
        "stdio",
      ],
      {
        stdin: "pipe",
        stdout: "pipe",
        stderr: "pipe",
      },
    );
    child.stdin.write(input);
    child.stdin.end();
    const [code, stderr] = await Promise.all([
      child.exited,
      new Response(child.stderr).text(),
      new Response(child.stdout).text(),
    ]);
    expect(code).not.toBe(0);
    expect(stderr).toContain("request frame ended early");
  },
);
