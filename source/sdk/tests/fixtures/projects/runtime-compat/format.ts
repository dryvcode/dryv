import { readFileSync, writeFileSync } from "node:fs";

for (const file of process.argv.slice(2)) {
  writeFileSync(file, `${readFileSync(file, "utf8").trim().toUpperCase()}\n`);
}
