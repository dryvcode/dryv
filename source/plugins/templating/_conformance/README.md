# Renderer conformance

`rich-context.{j2,hbs,liquid}` read the same context: a value classification, a presence
fact, one HTTP input group, path segments and one generated slot lookup. Each analysed
renderer's tests check that its template yields `rich-context.expected.json` as leaf
requirement paths: every exact path that is not a prefix of another one. Renderers may
also list parent objects they test before descending (Handlebars `{{#with}}`); the
engine merges those into the same request tree.

Mustache is render-only: it has no static analysis, so it is not part of this check.
