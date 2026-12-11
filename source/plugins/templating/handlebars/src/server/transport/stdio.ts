import {
  TEMPLATE_PROTOCOL_VERSION,
  TEMPLATE_SERVER_KIND,
} from "#root/src/protocol/contracts.js";

import { analysisAnswer, renderAnswer } from "./handlers.ts";
import { CAPABILITIES } from "./http.ts";

/**
 * The template protocol over standard input and output, for a client that started this process itself.
 *
 *     REQ <id> <op> <byte count>\n<body>\n      (op is info, analysis or render)
 *     RES <id> <ok|err> <byte count>\n<body>\n  (an err body is the message)
 *
 * Bodies are the JSON the HTTP endpoints take and return. Requests are answered in arrival order.
 */
export function answer(op: string, body: string): string {
  if (op === "info")
    return JSON.stringify({
      kind: TEMPLATE_SERVER_KIND,
      name: "handlebars",
      version: "0.0.0",
      protocolVersion: TEMPLATE_PROTOCOL_VERSION,
      ready: true,
      capabilities: CAPABILITIES,
    });
  if (op === "analysis")
    return JSON.stringify(analysisAnswer(JSON.parse(body)));
  if (op === "render") return JSON.stringify(renderAnswer(JSON.parse(body)));
  throw new TypeError(`unknown operation '${op}'`);
}

function frame(id: string, ok: boolean, body: string): Buffer {
  const data = Buffer.from(body, "utf8");
  return Buffer.concat([
    Buffer.from(`RES ${id} ${ok ? "ok" : "err"} ${data.length}\n`, "ascii"),
    data,
    Buffer.from("\n"),
  ]);
}

/** Splits the byte stream into requests; returns the unread remainder. */
export function drain(buffer: Buffer, write: (chunk: Buffer) => void): Buffer {
  for (;;) {
    const end = buffer.indexOf(0x0a);
    if (end < 0) return buffer;
    const [tag, id, op, count, ...extra] = buffer
      .subarray(0, end)
      .toString("ascii")
      .split(" ");
    if (tag !== "REQ" || !id || !op || !count || extra.length > 0)
      throw new TypeError("malformed request header");
    const size = Number(count);
    if (!/^\d+$/.test(count) || !Number.isSafeInteger(size) || size < 0)
      throw new TypeError("invalid request byte count");
    const bodyStart = end + 1;
    if (buffer.length < bodyStart + size + 1) return buffer;
    if (buffer[bodyStart + size] !== 0x0a)
      throw new TypeError("request body must end with a newline");
    const body = buffer.subarray(bodyStart, bodyStart + size).toString("utf8");
    buffer = buffer.subarray(bodyStart + size + 1);
    try {
      write(frame(id, true, answer(op, body)));
    } catch (error) {
      write(
        frame(
          id,
          false,
          error instanceof Error ? error.message : String(error),
        ),
      );
    }
  }
}

export async function serveStdio(): Promise<void> {
  let pending: Buffer = Buffer.alloc(0);
  for await (const chunk of process.stdin) {
    pending = drain(Buffer.concat([pending, chunk as Buffer]), (data) => {
      process.stdout.write(data);
    });
  }
  if (pending.length > 0) throw new TypeError("request frame ended early");
}
