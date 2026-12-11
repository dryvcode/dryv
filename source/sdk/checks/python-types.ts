import { resolve } from "node:path";

const root = resolve(import.meta.dir, "../../..");
const projects = [
  "source/engine/python/engine",
  "source/engine/python/api",
  "source/plugins/authoring/python/author",
  "source/plugins/authoring/python/compiler",
  "source/plugins/templating/jinja",
];
const editorOnly = process.argv.includes("--editor-only");
const projectFlag = process.argv.indexOf("--project");
const selectedProject =
  projectFlag < 0 ? undefined : process.argv[projectFlag + 1];
if (
  projectFlag >= 0 &&
  (!selectedProject || !projects.includes(selectedProject))
) {
  console.error("--project requires a maintained Python project path");
  process.exit(2);
}
const results = await Promise.all(
  projects
    .filter((project) => !selectedProject || project === selectedProject)
    .map(async (project) => {
      const cwd = resolve(root, project);
      const commands = [
        ...(editorOnly ? [] : [["uv", "run", "mypy"]]),
        [
          resolve(root, "node_modules/.bin/pyright"),
          "--pythonpath",
          resolve(cwd, ".venv/bin/python"),
          "src",
        ],
      ];
      let failed = false;
      for (const command of commands) {
        console.log(`Checking ${project}: ${command[0]}`);
        const child = Bun.spawn(command, {
          cwd,
          stdout: "pipe",
          stderr: "pipe",
        });
        const [stdout, stderr, code] = await Promise.all([
          new Response(child.stdout).text(),
          new Response(child.stderr).text(),
          child.exited,
        ]);
        console.log(`${project}\n${stdout}${stderr}`);
        failed ||= code !== 0;
      }
      return failed;
    }),
);
process.exit(results.some(Boolean) ? 1 : 0);
