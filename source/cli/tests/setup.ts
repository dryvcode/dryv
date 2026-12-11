import { beforeEach, afterEach } from "bun:test";
import { temporaryDirectories } from "#root/tests/support/workspace.ts";

const temporary = temporaryDirectories();
const previousHome = process.env.DRYV_HOME;
const previousStateHome = process.env.DRYV_STATE_HOME;
function isolatedHome(): void {
  process.env.DRYV_HOME = temporary.create();
  delete process.env.DRYV_STATE_HOME;
}
isolatedHome();
beforeEach(isolatedHome);
afterEach(() => {
  try {
    temporary.cleanup();
  } finally {
    delete process.env.DRYV_STATE_HOME;
  }
});
process.once("exit", () => {
  try {
    temporary.cleanup();
  } finally {
    if (previousHome === undefined) delete process.env.DRYV_HOME;
    else process.env.DRYV_HOME = previousHome;
    if (previousStateHome === undefined) delete process.env.DRYV_STATE_HOME;
    else process.env.DRYV_STATE_HOME = previousStateHome;
  }
});
