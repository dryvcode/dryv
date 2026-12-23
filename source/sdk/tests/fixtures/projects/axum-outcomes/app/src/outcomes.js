import { deepStrictEqual, equal } from "node:assert/strict";
import { configureApi, follow } from "answer-web";

const baseUrl = process.env.URL_UNDER_TEST;
configureApi({ baseUrl, redirect: "follow" });
const result = await follow();
equal(result.ok, true);
equal(result.status, Number(process.env.EXPECTED_STATUS));
equal(result.data.member, { 200: "ready", 202: "pending", 307: "moved" }[result.status]);
if (result.status === 307) {
  equal(result.data.headers.get("location"), "/another");
  equal(result.data.headers.get("cache-control"), "no-store");
  equal("body" in result.data, false);
} else {
  deepStrictEqual(result.data.body, JSON.parse(process.env.EXPECTED_PAYLOAD));
}

for (const response of [
  new Response(null, {status: 307}),
  new Response("{}", {status: 307,headers: {location: "/another"}}),
  new Response("{}", {status: 201}),
  new Response("null", {status: 200}),
  new Response("broken", {status: 202}),
]) {
  configureApi({ baseUrl, fetch: async () => response });
  const failed = await follow();
  equal(failed.ok, false);
  equal(failed.status, response.status);
}
