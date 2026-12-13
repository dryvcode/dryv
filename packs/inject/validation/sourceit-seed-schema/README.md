# SourceIt seed schemas

This pack renders one `<group>.schema.json` per group of stored Dryv entities in the selected application and store. Each table definition records its physical name, ID, columns, seed header, required columns, identity keys, and links. SourceIt reads this metadata when validating a CSV export.

## Use in a consumer project

Activate `inject/validation/sourceit-seed-schema` on the project's database application and select its store. For a local checkout, copy or vendor the pack under the project's configured local pack source and reference it by its relative pack path. Point the activation at a destination such as `./source/schema/sourceit/database` in that project. The pack uses the project's canonical Dryv input and needs no database connection.

An activation for a local pack source `project`, a store `main`, and a destination `sourceit-table-schemas` is:

```yaml
packs:
  sourceit-seed-schema:
    source: { $ref: "#/sources/packs/project", path: sourceit-seed-schema }
    store: { $ref: "#/stores/main" }
    destination: { $ref: "#/destinations/sourceit-table-schemas" }
```

Add the activation reference to the database application's `packs` list.

Point the SourceIt project's `sourceit.yml` at the generated directory and at the consumer-owned code glossary. Supply any reference CSVs under that project's `seed/data/` and put source mapping rules under `inputs/`. Keep these files together at a known revision in the consumer workspace. A consumer job can produce reference CSVs from its database when those rows are unavailable as seed files.

## CSV identity and links

A global unique index on `code` defines the preferred key. Otherwise the first unconditional composite unique index supplies the seed key. Partial unique indexes do not define CSV-wide identity. Tables without a supported identity remain visible in the generated documents with `x-seedable: false`.

Foreign keys retain their target table ID and physical target column in `x-link`. The seed view exposes a code alias such as `country_code`. Mzizi supplies its own immutable vocabulary of schema and table shorts. Its seed cells hold the identity path, for example `ke` or `fin.currency.kes`. SourceIt resolves that path through the target table and its reference rows. The pack neither allocates codes nor resolves rows from a database.

Project-specific export policy belongs with the project. Choose the receiving table and author the evidence mapping before exporting candidates or observations.

## Generate a standalone local bundle

`generate-bundle.py` compiles a consumer's `dryv/contracts/apps/sourceit.ts` using a prepared local Dryv checkout. Put the application's canonical name and the project-relative glossary path in `dryv/sourceit/project.json` under `application` and `code_glossary`. Keep the project's preparation recipes under `dryv/sourceit/inputs/`.

```sh
python3 /path/to/local/packs/packs/inject/validation/sourceit-seed-schema/generate-bundle.py \
  /path/to/consumer --dryv /path/to/local/dryv --output /path/to/new/bundle
```

The bundle contains `sourceit.yml`, the generated schemas, the consumer's glossary and its preparation recipes. Use it in a clean SourceIt project workspace and provide reference CSVs there when the target schema has code links.

## Local PostgreSQL import

Pass `--postgres` to `generate-bundle.py` to include a PostgreSQL snapshot of the exchange application from the sibling snapshot pack. A consumer can declare `local_import` in its `project.json` with `database` and `table`. The import path requires a dedicated application with one seedable table and a natural key.

Run `import-bundle.py PROJECT --bundle BUNDLE --csv CSV [CSV ...]`. It uses a local `psql` connection on loopback port 5432 as the local `postgres` role. It checks the CSV headers against the bundle, validates rows using PostgreSQL constraints, and upserts against the natural key. Duplicate incoming keys fail the batch. The default rolls back the entire transaction. Use `--apply` only for a deliberate local import. Generate a new bundle when the authored contract changes and reconcile an existing exchange table before loading incompatible changes.
