import { mkdtempSync } from "node:fs";
import os from "node:os";
import path from "node:path";

// Keep Dryv's user-level storage out of the real home directory during tests.
process.env.DRYV_HOME = mkdtempSync(path.join(os.tmpdir(), "dryv-test-home-"));

// A developer override must not redirect test state or trust into their real storage.
delete process.env.DRYV_STATE_HOME;
