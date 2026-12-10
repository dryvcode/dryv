import { expect, test } from "bun:test";

import {
  LOCAL_MAX_REQUEST_SIZE_MB,
  throwawayEngineEnvironment,
} from "#root/src/engine/throwaway.js";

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
