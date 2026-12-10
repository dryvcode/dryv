import { expect, test } from "bun:test";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { assertPublishCommit } from "#repo/source/sdk/checks/release-ref.ts";

test("publishing accepts main history and rejects unmerged or unsupported refs", () => {
  const cwd = mkdtempSync(join(tmpdir(), "dryv-publish-ref-"));
  const git = (...args: string[]): string => {
    const result = Bun.spawnSync(["git", ...args], { cwd });
    if (result.exitCode !== 0) throw new Error(result.stderr.toString());
    return result.stdout.toString().trim();
  };
  try {
    git("init", "-b", "main");
    git(
      "-c",
      "user.name=Release test",
      "-c",
      "user.email=release@example.invalid",
      "commit",
      "--allow-empty",
      "-m",
      "main commit",
    );
    const main = git("rev-parse", "HEAD");
    git("update-ref", "refs/remotes/origin/main", main);
    expect(() => assertPublishCommit("refs/heads/main", cwd)).not.toThrow();
    expect(() =>
      assertPublishCommit("refs/tags/compiler-ts-v0.1.0", cwd),
    ).not.toThrow();
    expect(() =>
      assertPublishCommit("refs/tags/engine-v0.1.0", cwd),
    ).not.toThrow();
    expect(() => assertPublishCommit("refs/heads/develop", cwd)).toThrow(
      "Publishing is not allowed",
    );
    expect(() => assertPublishCommit("refs/tags/random-v0.1.0", cwd)).toThrow(
      "Publishing is not allowed",
    );
    git("checkout", "-b", "unmerged");
    git(
      "-c",
      "user.name=Release test",
      "-c",
      "user.email=release@example.invalid",
      "commit",
      "--allow-empty",
      "-m",
      "unmerged commit",
    );
    expect(() =>
      assertPublishCommit("refs/tags/author-py-v0.1.0", cwd),
    ).toThrow("must already belong");
    // An earlier commit remains eligible after main advances.
    git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD"));
    git("checkout", "--detach", main);
    expect(() =>
      assertPublishCommit("refs/tags/author-ts-v0.1.0", cwd),
    ).not.toThrow();
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
});
