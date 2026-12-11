# Next.js app-router pack

Generates a typed Next.js app-router shell from portable Dryv meaning. Application destinations become navigation links, web Views become route pages, HTTP Operations become a fetch client, path-bound inputs become required client arguments with URL-encoded values, and resolved Theme roles become CSS custom properties.

The pack owns route slugs, React markup, CSS variable spelling, responsive CSS and fetch mechanics. It emits base roles as CSS custom properties and declared `color_scheme: dark` role overrides inside `@media (prefers-color-scheme: dark)`. This maps the mode selector without adding an OS probe to Runtime IR; the generated app environment determines whether that selector applies. Runtime IR owns only destinations/transitions, interaction intent, operations and semantic theme roles.

**Test:** `bun source/sdk/checks/packs.ts nextjs-app-router` generates the flagship application, runs TypeScript and Next.js production builds, and checks the emitted routes, operation client, encoded path arguments and resolved theme values.
