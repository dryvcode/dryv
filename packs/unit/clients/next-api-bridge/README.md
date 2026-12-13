# Next API Bridge pack

Generates Next.js **server actions** over [`next-api-bridge`](https://www.npmjs.com/package/next-api-bridge) for every HTTP operation.

| IR                                        | Generated                                                                                                                                    |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| operation with an HTTP facet              | `src/actions/<group>/<operation>.actions.ts` (`'use server'`): `<operation>(input)` and `<Operation>Input`                                   |
| `create` / `update` operation with a body | also `<operation>Action`, a `useActionState` form action                                                                                     |
| operations of a group                     | `src/routes/<group>.ts`: `<group>Routes`, strings for static paths and typed functions for parameterised ones (`src/routes/index.ts` barrel) |
| schema                                    | `src/types/<schema>.ts` interface                                                                                                            |
| enum                                      | `src/types/enums/<enum>.ts`                                                                                                                  |

Support files: `src/helpers/api.ts` (the server-only bridge client), `src/helpers/helpers.ts` (`ActionInput`, `requestOptions`, form-data cleaning) and `src/helpers/enum.ts`.

## Calling convention (`operation.client`)

Every action takes `{ params?, query?, body?, options? }` (via `ActionInput<Params, Query, Body>`, which makes `params` and `body` required when the operation has them) and resolves to `next-api-bridge`'s `ApiBridgeResponse<T>`: `{ success, message, body, status, … }`. `frontend/nextjs-app` binds to this slot.

## Form actions

```tsx
const [state, action, pending] = useActionState(createUserAction, null);
<form action={action}>
  <input name="displayName" />
  <input type="hidden" name="__redirect_path" value="/users" />
</form>;
```

Reserved fields start with `__` and never reach the API: `__redirect_path`, `__delete[:field]`, `__json_parse[:field]`, `__boolean[:field]`, `__number[:field]`, `__date[:field]` and `__path:<param>`.

## Configuration

`SERVER_URL` (or `NEXT_PUBLIC_API_URL`), `API_COOKIE_PREFIX`, `SERVER_APP_API_KEY`, `SERVER_APP_API_KEY_HEADER_KEY` and `ENABLE_VERBOSE_LOGGING`. Requires `next-api-bridge` ^0.1.10 and `server-only`.

## Use it

Activate `unit/clients/next-api-bridge` under `packs` in your `dryv.yaml`, from a pack source that points at a Dryv checkout; [Using a pack](../../../README.md) shows the source, destination and activation entries.

## Slots

- provides `operation.client`
- provides `schema.types`
- provides `property.enum.types`

Generated imports use `package_name` (default `next_api_bridge`) as a configured
package/root alias. For a destination at `out/client`, map
`next_api_bridge/*` to `out/client/src/*` in the consuming app's TypeScript paths
and use destination `imports: { root: "src", prefix: "next_api_bridge/" }`.
Keep that namespace resolvable at runtime through the app bundler or an installed package.
