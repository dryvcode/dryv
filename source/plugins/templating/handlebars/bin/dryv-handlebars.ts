#!/usr/bin/env node

import { serveStdio } from "#root/src/server/transport/stdio.js";

if (process.argv.length > 3 || (process.argv[2] ?? "stdio") !== "stdio") {
  console.error("Usage: dryv-handlebars [stdio]");
  process.exit(2);
}
await serveStdio();
