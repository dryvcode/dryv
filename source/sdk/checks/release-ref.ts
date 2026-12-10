import { resolve } from "node:path";

/** Branch names and tag names are separate GitHub filters; check both explicitly. */
export function assertPublishCommit(ref: string, cwd: string): void {
  if (
    ref !== "refs/heads/main" &&
    !/^refs\/tags\/(?:(?:author|compiler)-(?:ts|py)|engine)-v\d+\.\d+\.\d+$/.test(
      ref,
    )
  ) {
    throw new Error(`Publishing is not allowed from ${ref}`);
  }
  const result = Bun.spawnSync(
    ["git", "merge-base", "--is-ancestor", "HEAD", "refs/remotes/origin/main"],
    { cwd },
  );
  if (result.exitCode !== 0) {
    throw new Error("The publishing commit must already belong to origin/main");
  }
}

if (import.meta.main) {
  const cwd = resolve(import.meta.dir, "../../..");
  const fetched = Bun.spawnSync(
    [
      "git",
      "fetch",
      "origin",
      "+refs/heads/main:refs/remotes/origin/main",
      "--no-tags",
    ],
    { cwd, stdout: "inherit", stderr: "inherit" },
  );
  if (fetched.exitCode !== 0) process.exit(fetched.exitCode);
  assertPublishCommit(process.env.GITHUB_REF ?? "", cwd);
}
