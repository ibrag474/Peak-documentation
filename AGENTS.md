# Peak OS Handbook

## Investigation requests

When the user asks to investigate, treat the task as read-only unless they also
explicitly ask for changes. Inspect the available evidence and report findings,
verification limits, and any proposed fix. Do not edit repository files or apply
a fix without that explicit request.

## Where to work

- Edit the relevant article in `content/`. Use `README.md` for authoring examples and setup. Add new topics as Markdown in the appropriate section folder.
- Preserve article slugs and existing heading IDs. The filename after its numeric prefix sets the article URL. Cross-article heading links use `#article--heading`.
- Make layout and behavior changes in `src/`. Reuse the Peak OS theme, sidebar, code blocks, callouts, tables, figures, and search controls. Keep images in `assets/` so the builder can embed them.
- Generate `index.html` from the sources. It is the single distributable file, used both directly offline and through Settings at `/docs/`.

## Keep content grounded

- Verify changed commands, paths, API behavior, and defaults against the relevant workspace code or checked-in project material. Preserve existing qualifiers, examples, diagrams, tables, and exact code or patch text unless the requested edit changes them.
- Keep historical proposals and walkthroughs in their original context. Cover Peak OS and its Desktop Environment, with the inherited Firefox source documentation and links to that corpus outside the handbook's scope.
- For each Peak change to Firefox, document the implementation under Desktop Environment. Name the base revision and include the actual unified diff for every changed or new Firefox source file. Use the existing collapsible `View patch for …` blocks with `diff-add` and `diff-remove` styling, and link each file to its source.
- Edit migrated `.htmlfrag` files in place when they contain structure that matters, such as SVGs, patch formatting, or interactive figures. The original workspace articles are references for the migration.

## Verify the change

- Run `npm run docs:build` and `npm run docs:check` from `new-docs`. The build checks article and heading links and regenerates navigation and search from the sources.
- Use `npm run docs:verify-migration` when verifying the original import. Intentional edits to migrated articles will differ from that baseline. For those edits, review the changed content against the current source material.
- When changing layout, navigation, or search, open `index.html` from disk and check the affected behavior. Reading and navigation must work with JavaScript disabled. Search must work offline with JavaScript enabled. Check `/docs/` as well when changing how Help is served.
