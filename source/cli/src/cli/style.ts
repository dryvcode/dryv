/** Terminal look shared by every command: when to decorate, the logo, and the single live status line. */
import path from "node:path";
import { pathToFileURL } from "node:url";
import chalk from "chalk";

if (process.env.NO_COLOR !== undefined) chalk.level = 0;

/** A person is watching: a terminal, outside CI, without `--plain`. */
export function isInteractive(
  stream: { isTTY?: boolean } = process.stdout,
): boolean {
  return (
    stream.isTTY === true &&
    process.env.CI === undefined &&
    !process.argv.includes("--plain")
  );
}

export function logo(title: string, subtitle: string): string {
  return ` ${chalk.cyan("◢◣")}   ${chalk.bold(title)}\n ${chalk.cyan("◥◤")}   ${chalk.dim(subtitle)}`;
}

export function duration(milliseconds: number): string {
  return `${(milliseconds / 1000).toFixed(1)}s`;
}

export function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

/** A project path, clickable in terminals that support hyperlinks. */
export function fileLink(file: string, root?: string): string {
  if (root === undefined || !isInteractive()) return file;
  const url = pathToFileURL(path.resolve(root, file)).href;
  return `\u001B]8;;${url}\u0007${file}\u001B]8;;\u0007`;
}

const FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏";
let timer: ReturnType<typeof setInterval> | undefined;
let label = "";
let frame = 0;

function draw(): void {
  const width = Math.max(20, (process.stderr.columns ?? 80) - 4);
  frame = (frame + 1) % FRAMES.length;
  process.stderr.write(
    `\r\u001B[K${chalk.cyan(FRAMES[frame])} ${label.slice(0, width)}`,
  );
}

/** Show or update the one animated line. Does nothing unless stderr is a watched terminal. */
export function showStatus(text: string): void {
  if (!isInteractive(process.stderr)) return;
  label = text;
  if (timer === undefined) {
    timer = setInterval(draw, 80);
    timer.unref?.();
    draw();
  }
}

/** Remove the live line. Call before printing anything else so lines never run together. */
export function clearStatus(): void {
  if (timer === undefined) return;
  clearInterval(timer);
  timer = undefined;
  process.stderr.write("\r\u001B[K");
}
