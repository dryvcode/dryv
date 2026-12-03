import { mkdtempSync } from "node:fs";
import os from "node:os";
import path from "node:path";

// Keep Dryv's user-level storage out of the real home directory during tests.
process.env.DRYV_HOME = mkdtempSync(path.join(os.tmpdir(), "dryv-test-home-"));
