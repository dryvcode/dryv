# Application generators

These tools generate or run whole applications.

| Tool                                                       | What it does                                                                                                                                                                         | Scope                          |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------ |
| [JHipster](https://www.jhipster.tech/jdl/getting-started/) | Generates applications from JDL, its language for applications, entities and relationships. [Blueprints](https://www.jhipster.tech/modules/creating-a-blueprint/) change the output. | The JHipster ecosystem         |
| [Wasp](https://wasp.sh/docs)                               | A spec-driven full-stack framework built on React, Node.js and Prisma.                                                                                                               | That stack                     |
| [Encore](https://encore.dev/docs/ts)                       | A backend framework that also generates [typed clients](https://encore.dev/docs/typed-clients).                                                                                      | Applications built with Encore |

## How Dryv differs

Dryv is not a framework your application runs on. You pick packs for the stacks you want, and they write ordinary files into the places you configure. The model stays the same when you change a pack.

## Using them together

| Path                                                           | Status    |
| -------------------------------------------------------------- | --------- |
| Add generated parts to an existing project with `inject` packs | Available |
| Import JDL entities into a Dryv model                          | Planned   |
