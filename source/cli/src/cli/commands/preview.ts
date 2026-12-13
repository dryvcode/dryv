import { readFile } from "node:fs/promises";
import chalk from "chalk";
import { highlight } from "#root/src/cli/highlight.js";
import { resolveSafeProjectPath } from "#root/src/workspace/artifacts.js";

const PREVIEW_LINES = 40;

export async function runPreview(
  file: string,
  options: { readonly root: string; readonly full?: boolean },
): Promise<void> {
  const text = await readFile(
    resolveSafeProjectPath(options.root, file),
    "utf8",
  );
  const lines = text.replace(/\n$/, "").split("\n");
  const shown = options.full === true ? lines : lines.slice(0, PREVIEW_LINES);
  console.log(highlight(shown.join("\n"), file));
  if (lines.length > shown.length)
    console.log(
      chalk.dim(`… ${lines.length - shown.length} more lines · --full`),
    );
}
