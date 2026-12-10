import { expect, test } from "bun:test";
import { mkdir, mkdtemp, readdir, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import {
  checkpointRoot,
  parseCheckpointSettings,
} from "#root/src/workspace/checkpoints.js";
import {
  gitCacheRoot,
  projectStateRoot,
  resolveStorageRoots,
  touchProjectState,
} from "#root/src/workspace/storage.js";
import {
  trustWorkspace,
  workspaceTrustStatus,
} from "#root/src/workspace/trust.js";

test("storage uses the dryvx namespace in each OS's user directories", () => {
  const home = path.resolve("test-home");
  for (const [platform, cache, state] of [
    ["linux", ".cache/dryvx", ".local/state/dryvx"],
    ["darwin", "Library/Caches/dryvx", "Library/Application Support/dryvx"],
    ["win32", "AppData/Local/dryvx/Cache", "AppData/Local/dryvx/State"],
  ] as const) {
    expect(resolveStorageRoots({}, platform, home)).toEqual({
      cache: path.join(home, cache),
      state: path.join(home, state),
    });
  }
});

test("OS overrides are honored only on their OS", () => {
  const home = path.resolve("test-home");
  const env = {
    XDG_CACHE_HOME: path.resolve("xdg-cache"),
    XDG_STATE_HOME: path.resolve("xdg-state"),
    LOCALAPPDATA: path.resolve("local-app-data"),
  };
  expect(resolveStorageRoots(env, "linux", home)).toEqual({
    cache: path.join(env.XDG_CACHE_HOME, "dryvx"),
    state: path.join(env.XDG_STATE_HOME, "dryvx"),
  });
  expect(resolveStorageRoots(env, "win32", home)).toEqual({
    cache: path.join(env.LOCALAPPDATA, "dryvx", "Cache"),
    state: path.join(env.LOCALAPPDATA, "dryvx", "State"),
  });
  expect(resolveStorageRoots(env, "darwin", home)).toEqual(
    resolveStorageRoots({}, "darwin", home),
  );
});

test("explicit home and state overrides take precedence and resolve relative paths", () => {
  for (const platform of ["linux", "darwin", "win32"] as const) {
    const env = {
      DRYV_HOME: " storage-home ",
      XDG_CACHE_HOME: "unused-cache",
      XDG_STATE_HOME: "unused-state",
      LOCALAPPDATA: "unused-app-data",
    };
    expect(resolveStorageRoots(env, platform)).toEqual({
      cache: path.resolve("storage-home/cache"),
      state: path.resolve("storage-home/state"),
    });
    expect(
      resolveStorageRoots(
        { ...env, DRYV_STATE_HOME: " explicit-state " },
        platform,
      ),
    ).toEqual({
      cache: path.resolve("storage-home/cache"),
      state: path.resolve("explicit-state"),
    });
    expect(
      resolveStorageRoots({ DRYV_STATE_HOME: "explicit-state" }, platform)
        .state,
    ).toBe(path.resolve("explicit-state"));
  }
});

test("blank storage environment settings fall back to OS defaults", () => {
  const env = {
    DRYV_HOME: " ",
    DRYV_STATE_HOME: "",
    XDG_CACHE_HOME: "",
    XDG_STATE_HOME: " \t",
    LOCALAPPDATA: " ",
  };
  for (const platform of ["linux", "darwin", "win32"] as const) {
    expect(resolveStorageRoots(env, platform)).toEqual(
      resolveStorageRoots({}, platform),
    );
  }
});

test("bookkeeping shares user storage without creating project cache or state", async () => {
  const base = await mkdtemp(path.join(os.tmpdir(), "dryvx-storage-"));
  const root = path.join(base, "project");
  const keys = [
    "DRYV_HOME",
    "DRYV_STATE_HOME",
    "XDG_CACHE_HOME",
    "XDG_STATE_HOME",
  ] as const;
  const previous = keys.map((key) => process.env[key]);
  if (process.platform === "linux") {
    delete process.env.DRYV_HOME;
    process.env.XDG_CACHE_HOME = path.join(base, "xdg-cache");
    process.env.XDG_STATE_HOME = path.join(base, "xdg-state");
  } else {
    process.env.DRYV_HOME = path.join(base, "user-storage");
  }
  delete process.env.DRYV_STATE_HOME;
  try {
    await mkdir(root);
    const roots = resolveStorageRoots();
    const legacy = path.join(base, "xdg-state", "dryv");
    await trustWorkspace(root, { ...process.env, DRYV_STATE_HOME: legacy });
    expect((await workspaceTrustStatus(root)).trusted).toBe(false);

    const verify = async () => {
      const expected = resolveStorageRoots();
      await touchProjectState(root);
      const trust = await trustWorkspace(root);
      expect(trust.statePath.startsWith(`${expected.state}${path.sep}`)).toBe(
        true,
      );
      expect(
        projectStateRoot(root).startsWith(`${expected.state}${path.sep}`),
      ).toBe(true);
      expect(
        (
          await checkpointRoot(
            root,
            parseCheckpointSettings({ storage: "local" }),
          )
        ).startsWith(`${expected.state}${path.sep}`),
      ).toBe(true);
      expect(gitCacheRoot()).toBe(path.join(expected.cache, "git"));
      await mkdir(gitCacheRoot(), { recursive: true });
      await writeFile(path.join(gitCacheRoot(), "test-cache"), "cache");
      expect(await readdir(root)).toEqual([]);
    };
    await verify();
    expect((await readdir(roots.state)).sort()).toEqual([
      "approved",
      "projects",
      "trusted-workspaces",
    ]);
    process.env.DRYV_STATE_HOME = path.join(base, "separate-state");
    expect((await workspaceTrustStatus(root)).trusted).toBe(false);
    await verify();
    expect((await workspaceTrustStatus(root)).trusted).toBe(true);
  } finally {
    keys.forEach((key, index) => {
      const value = previous[index];
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    });
    await rm(base, { recursive: true, force: true });
  }
});
