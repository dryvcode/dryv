import { recordsFromState } from "#built-compiler";
import app from "./fixtures/guard.js";
const records = recordsFromState(app.snapshot(), "guard.ts");
const guard = records.find(
  (item) => item.kind === "query" && item.name === "geo.AreaGuard",
);
if (guard?.value.kind !== "transaction")
  throw new Error(
    "Built compiler does not lower transactional guard queries; rebuild Author and Compiler together",
  );
console.log(
  "Built compiler lowered a read-backed transaction guard with a typed check",
);
