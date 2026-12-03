import { expect, test } from "bun:test";

import {
  filterTerminalActions,
  renderTerminalUi,
  runTerminalUi,
  type TerminalUiAction,
  TUI_INPUT_REQUIRED,
} from "#root/src/cli/ui.js";

const actions: readonly TerminalUiAction[] = [
  {
    id: "status",
    label: "Status",
    description: "Inspect generated output drift.",
    shortcut: "s",
    run: async () => {},
  },
  {
    id: "doctor",
    label: "Doctor",
    description: "Inspect environment and remediation facts.",
    shortcut: "d",
    run: async () => {},
  },
  {
    id: "pack-add",
    label: "Add pack",
    description: "Add an explicit pack activation.",
    shortcut: "a",
    mutating: true,
    run: async () => {},
  },
];

test("full screen renderer shows project facts, actions and keyboard help", () => {
  const rendered = renderTerminalUi(
    {
      workspace: "/work/demo",
      project: "ready",
      trusted: true,
      pending: 12,
      drift: 2,
    },
    actions,
    0,
    { width: 72, height: 28 },
  );

  expect(rendered).toContain("Dryv · /work/demo");
  expect(rendered).toContain("✓ project   ready");
  expect(rendered).toContain("✓ trust     trusted");
  expect(rendered).toContain("managed     12");
  expect(rendered).toContain("drift       2");
  expect(rendered).toContain("> [s]  Status");
  expect(rendered).toContain("↑/↓ or j/k move");
});

test("full screen renderer marks mutating actions and exposes help without color", () => {
  const rendered = renderTerminalUi(
    {
      workspace: "/work/demo",
      project: "ready",
      trusted: false,
    },
    actions,
    2,
    { width: 76, help: true },
  );

  expect(rendered).toContain("Add pack · mutates after approval");
  expect(rendered).toContain("normal Dryv trust/preview/approval rules");
  expect(rendered).not.toContain("\u001b[");
});

test("command palette filtering is deterministic and searches descriptions", () => {
  expect(
    filterTerminalActions(actions, "env").map((action) => action.id),
  ).toEqual(["doctor"]);
  expect(
    filterTerminalActions(actions, "pack add").map((action) => action.id),
  ).toEqual(["pack-add"]);
  expect(filterTerminalActions(actions, "")).toEqual(actions);
});

test("command palette rendering shows an empty result safely", () => {
  const rendered = renderTerminalUi(
    {
      workspace: "/work/demo",
      project: "not-ready",
      trusted: false,
    },
    [],
    0,
    { paletteQuery: "missing", width: 64 },
  );

  expect(rendered).toContain("Command palette / missing");
  expect(rendered).toContain("No commands match.");
  expect(rendered).toContain("! project   not-ready");
});

test("full screen UI refuses non-interactive streams before changing terminal state", async () => {
  const stdin = { isTTY: false } as unknown as NodeJS.ReadStream;
  const stdout = { isTTY: false } as unknown as NodeJS.WriteStream;

  await expect(
    runTerminalUi({
      actions,
      summary: async () => ({
        workspace: "/work/demo",
        project: "ready",
        trusted: true,
      }),
      stdin,
      stdout,
    }),
  ).rejects.toThrow(TUI_INPUT_REQUIRED);
});
