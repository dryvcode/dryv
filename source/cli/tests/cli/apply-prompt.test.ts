import { expect, test } from "bun:test";

import {
  applyPrompt,
  defaultInteractionPolicy,
} from "#root/src/cli/interaction.js";

const policy = defaultInteractionPolicy({
  stdinTTY: true,
  stdoutTTY: true,
  ci: false,
});

function keys(...values: string[]): () => Promise<string> {
  return async () => values.shift() ?? "n";
}

test("enter takes the default and d shows the diff before asking again", async () => {
  const quiet = (): void => {};
  let diffs = 0;
  const show = (): void => {
    diffs += 1;
  };

  expect(
    await applyPrompt("Apply?", policy, true, show, keys("enter"), quiet),
  ).toBe(true);
  expect(
    await applyPrompt("Apply?", policy, false, show, keys("enter"), quiet),
  ).toBe(false);
  expect(
    await applyPrompt("Apply?", policy, false, show, keys("d", "y"), quiet),
  ).toBe(true);
  expect(diffs).toBe(1);
});
