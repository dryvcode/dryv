import { strict as assert } from "node:assert";
import type { Notice } from "@fixture/daemon/core/unions";

const notice: Notice = {
  kind: "recorded",
  entries: ["entry"],
  detail: { kind: "enabled", value: false },
};
assert.deepEqual(JSON.parse(JSON.stringify(notice)), {
  kind: "recorded",
  entries: ["entry"],
  detail: { kind: "enabled", value: false },
});
// @ts-expect-error An internal member has no adjacent payload wrapper.
const invalid: Notice = { kind: "recorded", value: { entries: ["entry"] } };
assert.ok(invalid);
