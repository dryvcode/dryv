import { deepStrictEqual, equal } from "node:assert/strict";
import { browse, configureApi } from "answer-web";

configureApi({ baseUrl: process.env.URL_UNDER_TEST });
const first = await browse({});
equal(first.ok, true);
deepStrictEqual(first.data.items, [
  { kind: "ready", value: { id: "a" } },
  { kind: "pending", value: { ticket: "b" } },
]);
equal(first.data.next, "b");
const last = await browse({ after: first.data.next });
equal(last.ok, true);
deepStrictEqual(last.data.items, [{ kind: "ready", value: { id: "c" } }]);
equal(last.data.next, undefined);
equal((await browse({ limit: 4 })).status, 422);
