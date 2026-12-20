# Peak OS Handbook

Open [index.html](index.html) directly in a browser. The file contains the handbook, layout, images, and search index. Reading and navigation also work with JavaScript disabled. Settings opens the handbook through `/docs/` when this workspace is present. The Debian packaging script copies the same generated file into the installed Help directory.

## Build and check

From `~/PeakOS/new-docs`, install the Python dependencies into a virtual environment and build the handbook.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
npm run docs:build
npm run docs:check
```

The build only needs the files in this directory. `npm run docs:check` checks the links between articles and compares the generated file with the current sources. `npm run docs:verify-migration` compares the initial imported fragments with the original articles in the workspace. It will report an article after its handbook copy has been edited.

## Edit or add an article

Edit the topic in `content/`. New articles can use Markdown. The imported articles use `.htmlfrag` files so their original prose, code and diff formatting, diagrams, tables, and interactive markup carry over. Each fragment contains just the article content.

1. Place an article in one of the five section folders. Use an ordered filename such as `content/settings/03-network-troubleshooting.md`. The filename becomes the permanent link `#network-troubleshooting`.
2. Start the file with a single level-one title. Use headings for the sections and normal Markdown for paragraphs, lists, and tables. The build creates the navigation entry, heading anchors, and search entries.
3. Link to another article with `[Wi-Fi settings](#wifi-settings)` or to a heading with `[Internet access and sign-in](#wifi-settings--internet)`. A heading with an explicit HTML `id` keeps its link when its text changes.
4. Store local images in `assets/` and use `![Description](assets/example.png)`. Include useful alternative text. The build embeds the image into `index.html`.
5. Run `npm run docs:build` and open `index.html` to check your changes.

A block quotation or `<aside class="callout">` can hold a note. Use a fenced code block for commands and `<details>` with a `<summary>` for long examples. Code receives a copy button automatically. More complex figures can use `<figure>` with `<figcaption>` and an accessible inline SVG. `src/shell.html.in`, `src/handbook.css`, and the two scripts in `src/` provide the shared layout and behavior.

Links to workspace source files are relative to the handbook's directory and work when it is opened from the workspace. The development VM article links to `dev-site/index.html`, which its setup creates.
# Peak-documentation
