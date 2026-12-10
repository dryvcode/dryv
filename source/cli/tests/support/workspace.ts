import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export interface TemporaryDirectories {
  create(): string;
  cleanup(): void;
}

/** A suite owns its directories and registers cleanup in its own lifecycle. */
export function temporaryDirectories(): TemporaryDirectories {
  const roots: string[] = [];
  return {
    create(): string {
      const root = mkdtempSync(join(tmpdir(), "dryv-test-"));
      roots.push(root);
      return root;
    },
    cleanup(): void {
      const failures: unknown[] = [];
      for (const root of roots.splice(0)) {
        try {
          rmSync(root, { recursive: true, force: true });
        } catch (error) {
          failures.push(error);
        }
      }
      if (failures.length > 0)
        throw new AggregateError(
          failures,
          "temporary directory cleanup failed",
        );
    },
  };
}
