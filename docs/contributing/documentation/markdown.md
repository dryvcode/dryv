# Markdown profile

Use plain `.md` without required frontmatter. One H1 names the page; use descriptive ATX H2/H3 headings without skipped levels. Prefer short task-focused pages and precise tables over repeated explanations.

Use [CommonMark](https://spec.commonmark.org/0.31.2/) and [GitHub Flavored Markdown](https://github.github.com/gfm/) links, lists, tables and fenced code. Give every public code fence a language (`text` for console output), and keep copyable examples distinct from partial illustrations. Code titles (`title="file.py"`) and adjacent language tabs (`tab="Python"`) are optional enhancements; all alternatives must remain readable in raw Markdown.

Supported callouts are NOTE, TIP, WARNING and IMPORTANT. Do not rely on MDX, JSX, arbitrary HTML, scripts or custom include directives. HTML comments may carry managed-snippet identifiers.

## Diagrams and accessibility

Use small Mermaid flowcharts or sequence diagrams only when they explain relationships more clearly than prose. Follow [Mermaid accessibility guidance](https://mermaid.js.org/config/accessibility.html). Include `accTitle` and `accDescr`, with equivalent nearby prose. Every image needs meaningful alt text. Essential information must remain readable without JavaScript and searchable outside diagram markup.

Static diagrams are the default. Any interactive or animated presentation requires separate website work with keyboard access, reduced-motion support, pause controls where needed, and a static equivalent. Do not add page scripts or export duplicate bitmap versions of every diagram.

## Links and indexes

Use relative links to maintained docs and sources, with valid heading fragments. Keep relevant index pages updated when adding or moving a page. Preserve document IDs and website routes independently of disk paths. Avoid bare directory links when a maintained README is the intended destination.

The checker validates the Markdown AST and catalog. Website rendering, search, raw Markdown and AI exports must consume the same approved document set. Site-specific implementation and credentials remain outside this repository.
