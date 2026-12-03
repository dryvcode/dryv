import { emitKeypressEvents } from "node:readline";

export interface TerminalUiAction {
  readonly id: string;
  readonly label: string;
  readonly description: string;
  readonly shortcut?: string;
  readonly mutating?: boolean;
  readonly run: () => Promise<void>;
}

export interface TerminalUiSummary {
  readonly workspace: string;
  readonly project: "ready" | "not-ready";
  readonly trusted: boolean;
  readonly packs?: number;
  readonly pending?: number;
  readonly drift?: number;
}

export interface TerminalUiOptions {
  readonly actions: readonly TerminalUiAction[];
  readonly summary: () => Promise<TerminalUiSummary>;
  readonly stdin?: NodeJS.ReadStream;
  readonly stdout?: NodeJS.WriteStream;
}

interface Keypress {
  readonly chunk: string;
  readonly name: string | undefined;
  readonly ctrl: boolean;
}

export const TUI_INPUT_REQUIRED = "DRYV_TUI_INPUT_REQUIRED" as const;

function visibleWidth(value: string): number {
  // biome-ignore lint/suspicious/noControlCharactersInRegex: Match ANSI terminal control sequences.
  return value.replace(/\u001B\[[0-9;?]*[A-Za-z]/g, "").length;
}

function truncate(value: string, width: number): string {
  if (width <= 1) return value.slice(0, Math.max(0, width));
  if (visibleWidth(value) <= width) return value;
  return `${value.slice(0, Math.max(0, width - 1))}…`;
}

function pad(value: string, width: number): string {
  const clipped = truncate(value, width);
  return clipped + " ".repeat(Math.max(0, width - visibleWidth(clipped)));
}

export function filterTerminalActions(
  actions: readonly TerminalUiAction[],
  query: string,
): readonly TerminalUiAction[] {
  const normalized = query.trim().toLowerCase();
  if (normalized === "") return actions;
  const terms = normalized.split(/\s+/);
  return Object.freeze(
    actions.filter((action) => {
      const haystack =
        `${action.id} ${action.label} ${action.description} ${action.shortcut ?? ""}`.toLowerCase();
      return terms.every((term) => haystack.includes(term));
    }),
  );
}

export function renderTerminalUi(
  summary: TerminalUiSummary,
  actions: readonly TerminalUiAction[],
  selected: number,
  options: {
    readonly width?: number;
    readonly height?: number;
    readonly paletteQuery?: string | null;
    readonly help?: boolean;
  } = {},
): string {
  const width = Math.max(48, Math.min(options.width ?? 88, 120));
  const inner = width - 4;
  const lines: string[] = [];
  const border = "─".repeat(width - 2);

  lines.push(`┌${border}┐`);
  lines.push(`│ ${pad(`Dryv · ${summary.workspace}`, inner)} │`);
  lines.push(`├${border}┤`);
  lines.push(`│ ${pad("Project", inner)} │`);
  lines.push(
    `│ ${pad(`  ${summary.project === "ready" ? "✓" : "!"} project   ${summary.project}`, inner)} │`,
  );
  lines.push(
    `│ ${pad(`  ${summary.trusted ? "✓" : "!"} trust     ${summary.trusted ? "trusted" : "untrusted"}`, inner)} │`,
  );
  if (summary.packs !== undefined)
    lines.push(`│ ${pad(`  packs       ${summary.packs}`, inner)} │`);
  if (summary.pending !== undefined)
    lines.push(`│ ${pad(`  managed     ${summary.pending}`, inner)} │`);
  if (summary.drift !== undefined)
    lines.push(`│ ${pad(`  drift       ${summary.drift}`, inner)} │`);

  lines.push(`├${border}┤`);
  if (options.paletteQuery !== null && options.paletteQuery !== undefined) {
    lines.push(
      `│ ${pad(`Command palette / ${options.paletteQuery}`, inner)} │`,
    );
  } else {
    lines.push(`│ ${pad("Actions", inner)} │`);
  }

  const maxActions = Math.max(3, (options.height ?? 28) - 14);
  const visible = actions.slice(0, maxActions);
  if (visible.length === 0) {
    lines.push(`│ ${pad("  No commands match.", inner)} │`);
  } else {
    visible.forEach((action, index) => {
      const marker = index === selected ? ">" : " ";
      const key = action.shortcut === undefined ? " " : `[${action.shortcut}]`;
      const suffix =
        action.mutating === true ? " · mutates after approval" : "";
      lines.push(
        `│ ${pad(`${marker} ${key.padEnd(4)} ${action.label}${suffix}`, inner)} │`,
      );
      if (index === selected)
        lines.push(`│ ${pad(`       ${action.description}`, inner)} │`);
    });
  }

  lines.push(`├${border}┤`);
  lines.push(
    `│ ${pad("↑/↓ or j/k move · Enter run · / commands · ? help · q quit", inner)} │`,
  );
  if (options.help === true) {
    lines.push(
      `│ ${pad("Mutating actions still use normal Dryv trust/preview/approval rules.", inner)} │`,
    );
    lines.push(
      `│ ${pad("The TUI stores no project semantics; it dispatches ordinary CLI operations.", inner)} │`,
    );
  }
  lines.push(`└${border}┘`);
  return lines.join("\n");
}

function alternateScreen(stdout: NodeJS.WriteStream, enabled: boolean): void {
  stdout.write(
    enabled ? "\u001B[?1049h\u001B[?25l" : "\u001B[?25h\u001B[?1049l",
  );
}

function clearAndWrite(stdout: NodeJS.WriteStream, content: string): void {
  stdout.write(`\u001B[2J\u001B[H${content}`);
}

function nextKey(stdin: NodeJS.ReadStream): Promise<Keypress> {
  return new Promise((resolve) => {
    const onKey = (
      chunk: string,
      key: { readonly name?: string; readonly ctrl?: boolean },
    ): void => {
      stdin.off("keypress", onKey);
      resolve({
        chunk,
        name: key.name,
        ctrl: key.ctrl === true,
      });
    };
    stdin.on("keypress", onKey);
  });
}

async function waitForReturn(
  stdin: NodeJS.ReadStream,
  stdout: NodeJS.WriteStream,
): Promise<void> {
  stdout.write("\nPress Enter to return to Dryv UI...");
  while (true) {
    const key = await nextKey(stdin);
    if (key.name === "return" || key.name === "enter") return;
    if (key.ctrl && key.name === "c") return;
  }
}

export async function runTerminalUi(options: TerminalUiOptions): Promise<void> {
  const stdin = options.stdin ?? process.stdin;
  const stdout = options.stdout ?? process.stdout;
  if (!stdin.isTTY || !stdout.isTTY || process.env.CI !== undefined) {
    const error = new Error(
      `${TUI_INPUT_REQUIRED}: full-screen UI requires an interactive terminal`,
    );
    error.name = TUI_INPUT_REQUIRED;
    throw error;
  }

  emitKeypressEvents(stdin);
  const previousRaw = stdin.isRaw === true;
  stdin.setRawMode?.(true);
  stdin.resume();

  let selected = 0;
  let paletteQuery: string | null = null;
  let help = false;
  let running = true;

  const currentActions = (): readonly TerminalUiAction[] =>
    paletteQuery === null
      ? options.actions
      : filterTerminalActions(options.actions, paletteQuery);

  const redraw = async (): Promise<void> => {
    const actions = currentActions();
    selected = Math.max(0, Math.min(selected, Math.max(0, actions.length - 1)));
    clearAndWrite(
      stdout,
      renderTerminalUi(await options.summary(), actions, selected, {
        width: stdout.columns,
        height: stdout.rows,
        paletteQuery,
        help,
      }),
    );
  };

  const onResize = (): void => {
    void redraw();
  };

  stdout.on("resize", onResize);
  alternateScreen(stdout, true);

  try {
    await redraw();
    while (running) {
      const key = await nextKey(stdin);
      let action: TerminalUiAction | undefined;

      if (key.ctrl && key.name === "c") {
        running = false;
      } else if (paletteQuery !== null) {
        if (key.name === "escape") {
          paletteQuery = null;
          selected = 0;
        } else if (key.name === "backspace") {
          paletteQuery = paletteQuery.slice(0, -1);
          selected = 0;
        } else if (key.name === "up") {
          selected = Math.max(0, selected - 1);
        } else if (key.name === "down") {
          selected = Math.min(
            Math.max(0, currentActions().length - 1),
            selected + 1,
          );
        } else if (key.name === "return" || key.name === "enter") {
          action = currentActions()[selected];
        } else if (key.chunk.length === 1 && !key.ctrl) {
          paletteQuery += key.chunk;
          selected = 0;
        }
      } else if (key.chunk === "q") {
        running = false;
      } else if (key.chunk === "?") {
        help = !help;
      } else if (key.chunk === "/") {
        paletteQuery = "";
        selected = 0;
      } else if (key.name === "up" || key.chunk === "k") {
        selected = Math.max(0, selected - 1);
      } else if (key.name === "down" || key.chunk === "j") {
        selected = Math.min(
          Math.max(0, options.actions.length - 1),
          selected + 1,
        );
      } else if (key.name === "return" || key.name === "enter") {
        action = options.actions[selected];
      } else {
        action = options.actions.find(
          (candidate) => candidate.shortcut === key.chunk,
        );
      }

      if (action !== undefined) {
        alternateScreen(stdout, false);
        try {
          await action.run();
          await waitForReturn(stdin, stdout);
        } finally {
          alternateScreen(stdout, true);
          paletteQuery = null;
          selected = 0;
        }
      }

      if (running) await redraw();
    }
  } finally {
    stdout.off("resize", onResize);
    stdin.setRawMode?.(previousRaw);
    stdin.pause();
    alternateScreen(stdout, false);
  }
}
