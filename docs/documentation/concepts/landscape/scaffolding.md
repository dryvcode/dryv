# Scaffolding and language tools

Scaffolding tools create files from templates. Language tools help you design a language and generate from it.

| Tool                                                        | What it does                                                          |
| ----------------------------------------------------------- | --------------------------------------------------------------------- |
| [Nx generators](https://nx.dev/docs/features/generate-code) | Create and change code in a workspace.                                |
| [Copier](https://copier.readthedocs.io/en/stable/)          | Creates projects from templates and updates them as templates change. |
| [Cookiecutter](https://cookiecutter.readthedocs.io/)        | Creates projects from templates.                                      |
| [Yeoman](https://yeoman.io/)                                | Runs community generators.                                            |
| [Xtext](https://eclipse.dev/Xtext/documentation/)           | A framework for building your own domain-specific language.           |

## How Dryv differs

Dryv templates read a typed model of your application, so a new entity or operation reaches every pack that uses it. With a language tool you design that model yourself; Dryv provides one.

## Using them together

| Path                                                                                          | Status    |
| --------------------------------------------------------------------------------------------- | --------- |
| Create the project with a scaffolding tool, then add generated parts with Dryv `inject` packs | Available |
| Call Dryv from an Nx generator or template task                                               | Planned   |
