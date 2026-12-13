# Next.js app pack

Generates Next.js App Router pages from views, with a typed API call for every HTTP operation and forms and results driven by schema field metadata.

| IR                           | Generated                                                                                                                                                                  |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| view                         | `src/app/<group>/<view>/page.tsx`, a client component                                                                                                                      |
| `collect` part               | `DryvForm` built from the input port's schema fields; submitting calls the operation                                                                                       |
| `present` part               | `DryvResult` showing the operation's latest result (only the `select`ed fields, when given). The page calls the operation on load unless a form in the same view feeds it. |
| `invoke` part                | a button that calls the operation                                                                                                                                          |
| operation with an HTTP facet | `src/lib/api/<group>/<operation>.ts`: a typed function plus `<operation>InputFields` / `<operation>OutputFields`                                                           |
| schema                       | `src/lib/types/<schema>.ts`: an interface plus `<Schema>Fields` metadata                                                                                                   |
| enum                         | `src/lib/types/<enum>.enum.ts`                                                                                                                                             |

Support files, written once per generation: `src/lib/dryv/transport.ts` (`fetch` against `NEXT_PUBLIC_API_URL`), `src/components/dryv/dryv-form.tsx` and `src/components/dryv/dryv-result.tsx`.

**Current limits:**

- Routes use each operation's local path (`facets.http.path.local`), as the other HTTP packs do.
- Forms cover string, number, boolean, enum and date fields. Nested schemas and arrays aren't editable yet.

## Use it

Point the destination at your Next.js source root (the folder that holds `src/`). Activate `unit/frontend/nextjs-app` under `packs` in your `dryv.yaml`, from a pack source that points at a Dryv checkout; [Using a pack](../../../README.md) shows the source, destination and activation entries.

The app root must configure the `@/*` TypeScript/Next alias to its own src root.
Configure the code destination with `imports: { root: "src", prefix: "@/" }`.
Generated imports use this root alias; optional bound clients use their own explicit
destination prefix/package namespace. No parent-relative imports are emitted.

Array field metadata retains the element schema, so `{ items: Task[] }` results show
Task columns instead of an empty `items` column. Successful collect submissions reset
the form and refresh the view's already-presented queries. Empty collections have a
clear status message, and result table headers use column scopes.
