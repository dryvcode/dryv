import packageJson from "#root/package.json" with { type: "json" };

/** The CLI's version, from package.json (inlined into dist/dryv.js at build time). */
export const CLI_VERSION: string = packageJson.version;
