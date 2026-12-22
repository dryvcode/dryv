import { strict as assert } from "node:assert";
import { configureApi, upload } from "upload-ts";
import { replace } from "upload-ts/app/files/replace";

configureApi({
  baseUrl: process.argv[2]!,
  headers: { "Content-Type": "application/json" },
});
const photo = new Blob([new Uint8Array([0, 255, 13, 10, 4])], {
  type: "image/png",
});
assert.equal(
  (await upload({ title: "夏", photo, extras: [photo, photo] })).status,
  204,
);
assert.equal((await replace({ image: photo, revision: "v1" })).status, 204);
