# Dryv and related tools

Many good tools generate code from a description. This section explains what they do, how Dryv differs and how they can work with Dryv's model.

Dryv's model says what your software means: its data and how it is stored, operations, policies, events, workflows and views. It doesn't depend on a language, framework, transport or database. [Packs](../../reference/packs/README.md) decide what comes out, using ordinary templates. A pack can render any text file, such as source code, configuration or documentation, and copy any other file alongside it.

| Family                                              | Examples                                      | They start from                             | Dryv starts from                                   |
| --------------------------------------------------- | --------------------------------------------- | ------------------------------------------- | -------------------------------------------------- |
| [API languages](api-languages.md)                   | Smithy, TypeSpec, AsyncAPI, Protobuf, GraphQL | An API or message description               | A model of the application, APIs included          |
| [SDK generators](sdk-generators.md)                 | OpenAPI Generator, Kiota, Speakeasy, Fern     | An API description                          | The same model that drives your backend            |
| [Data tools](data-tools.md)                         | Prisma, Drizzle, CUE                          | Data schemas and constraints                | Data together with the operations that use it      |
| [Application generators](application-generators.md) | JHipster, Wasp, Encore                        | A supported set of stacks                   | Packs you choose                                   |
| [Scaffolding and language tools](scaffolding.md)    | Nx, Copier, Cookiecutter, Yeoman, Xtext       | Templates and prompts, or your own language | Templates that read a ready-made application model |

Each page lists ways to use the tools together. **Available** means the Dryv pack or feature exists today. **Planned** means it is intended and not yet built.

The descriptions of other tools were checked against their documentation in December 2026. Follow the links for their current features.
