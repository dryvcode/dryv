import { expect, test } from "bun:test";
import { localApiUrl } from "#root/src/cli/defaults.js";

import {
  LOCAL_MAX_REQUEST_SIZE_MB,
  throwawayEngineEnvironment,
} from "#root/src/engine/throwaway.js";

test("only example runs move the temporary Engine off the default port", () => {
  expect(localApiUrl({})).toBe("http://127.0.0.1:8750");
  expect(localApiUrl({ DRYV_EXAMPLE_ENGINE_PORT: "18763" })).toBe(
    "http://127.0.0.1:18763",
  );
  for (const port of ["0", "65536", "80@remote", "42/api"])
    expect(() => localApiUrl({ DRYV_EXAMPLE_ENGINE_PORT: port })).toThrow(
      "DRYV_EXAMPLE_ENGINE_PORT",
    );
});

test("the temporary Engine starts with a request limit above the 64 MiB default", () => {
  const environment = throwawayEngineEnvironment({});
  expect(environment.DRYV_API_MAX_REQUEST_SIZE_MB).toBe(
    LOCAL_MAX_REQUEST_SIZE_MB,
  );
  expect(Number(LOCAL_MAX_REQUEST_SIZE_MB)).toBeGreaterThan(256);
});

test("a request limit already in the environment is kept", () => {
  expect(
    throwawayEngineEnvironment({ DRYV_API_MAX_REQUEST_SIZE_MB: "128" })
      .DRYV_API_MAX_REQUEST_SIZE_MB,
  ).toBe("128");
});
