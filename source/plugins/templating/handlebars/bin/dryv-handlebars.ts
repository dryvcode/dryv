#!/usr/bin/env bun

import { parseArgs } from "node:util";

import { createApp } from "#root/src/server/app.js";

function usage(): never {
  console.error(
    "Usage: dryv-handlebars serve [--host <host>] [--port <port>] | stdio",
  );
  process.exit(2);
}

const [command, ...arguments_] = process.argv.slice(2);
if (command === "stdio") {
  const { serveStdio } = await import("#root/src/server/transport/stdio.js");
  await serveStdio();
  process.exit(0);
}
if (command !== "serve") usage();

const { values } = parseArgs({
  args: arguments_,
  options: {
    host: { type: "string", default: "127.0.0.1" },
    port: { type: "string", default: "8766" },
  },
  strict: true,
  allowPositionals: false,
});

const host = values.host ?? "127.0.0.1";
const port = Number(values.port ?? "8766");
if (!Number.isInteger(port) || port < 1 || port > 65_535) {
  throw new TypeError("--port must be an integer between 1 and 65535");
}

const app = await createApp();
await app.listen({ host, port });
console.log(
  `Dryv Handlebars template server listening on http://${host}:${port}`,
);

let closing = false;
async function close(): Promise<void> {
  if (closing) return;
  closing = true;
  await app.close();
}

process.once("SIGINT", () => void close());
process.once("SIGTERM", () => void close());
