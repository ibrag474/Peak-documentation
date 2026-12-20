function initializeNavigation() {
  const sidebar = document.querySelector(".sidebar");
  const links = new Map(
    [...sidebar.querySelectorAll(".site-nav a")].map((link) => [
      link.hash.slice(1),
      link,
    ]),
  );
  const articles = [...document.querySelectorAll("#content > article")];
  const handbookTitle = document.title;
  const viewport = window.visualViewport;
  let currentArticle;
  let scrollFrame;

  function setCurrentArticle(article) {
    if (article === currentArticle) return;

    links.get(currentArticle?.id)?.removeAttribute("aria-current");
    currentArticle = article;
    const link = links.get(article.id);
    link.setAttribute("aria-current", "location");
    document.title = `${link.textContent} — ${handbookTitle}`;

    if (sidebar.scrollHeight > sidebar.clientHeight) {
      const linkBounds = link.getBoundingClientRect();
      const sidebarBounds = sidebar.getBoundingClientRect();
      const visibleTop = sidebarBounds.top + 8;
      const visibleBottom = sidebarBounds.bottom - 8;
      if (linkBounds.top < visibleTop) {
        sidebar.scrollTop += linkBounds.top - visibleTop;
      } else if (linkBounds.bottom > visibleBottom) {
        sidebar.scrollTop += linkBounds.bottom - visibleBottom;
      }
    }
  }

  function updateFromScroll() {
    scrollFrame = undefined;
    const readingLine = viewport.offsetTop + Math.min(64, viewport.height / 4);
    let article = articles[0];

    // The last article may never reach the reading line before the page ends.
    if (
      viewport.pageTop > 0 &&
      document.scrollingElement.scrollHeight - (viewport.pageTop + viewport.height) <= 1
    ) {
      article = articles.at(-1);
    } else {
      for (const candidate of articles) {
        if (candidate.getBoundingClientRect().top > readingLine) break;
        article = candidate;
      }
    }

    if (article === currentArticle) return;
    setCurrentArticle(article);
    history.replaceState(history.state, "", links.get(article.id).hash);
  }

  function scheduleScrollUpdate() {
    scrollFrame ??= requestAnimationFrame(updateFromScroll);
  }

  function updateLocation(focusTarget = false) {
    cancelAnimationFrame(scrollFrame);
    scrollFrame = undefined;
    const target = document.getElementById(location.hash.slice(1));
    const details = [];
    for (
      let parent = target?.parentElement;
      parent;
      parent = parent.parentElement
    ) {
      if (parent instanceof HTMLDetailsElement) details.push(parent);
    }
    for (const disclosure of details) disclosure.open = true;
    if (details.length || focusTarget) target?.scrollIntoView();
    if (focusTarget) target?.focus({ preventScroll: true });
    setCurrentArticle(target?.closest("#content > article") ?? articles[0]);
  }

  window.addEventListener("hashchange", () => updateLocation());
  window.addEventListener("scroll", scheduleScrollUpdate, { passive: true });
  viewport.addEventListener("scroll", scheduleScrollUpdate, { passive: true });
  viewport.addEventListener("resize", scheduleScrollUpdate);
  updateLocation();
  return updateLocation;
}

function findMatches(records, query) {
  const terms = [...new Set(query.toLowerCase().split(/\s+/))];
  const phrase = terms.join(" ");
  return records
    .flatMap((record) => {
      const [anchor, article, title, heading, body] = record;
      const fields = [title, heading, body].map((field) => field.toLowerCase());
      if (!terms.every((term) => fields.some((field) => field.includes(term))))
        return [];
      const score = terms.reduce(
        (total, term) =>
          total +
          (fields[0].includes(term) ? 20 : 0) +
          (fields[1].includes(term) ? 14 : 0) +
          (fields[2].includes(term) ? 2 : 0),
        0,
      );
      const phraseBonus =
        fields[0] === phrase && !heading
          ? 32
          : fields[1].includes(phrase)
            ? 18
            : 0;
      const articleBonus =
        anchor === article && fields[0].includes(phrase) ? 12 : 0;
      return [{ record, score: score + phraseBonus + articleBonus }];
    })
    .sort((left, right) => right.score - left.score);
}

function searchSnippet(body, terms) {
  const lower = body.toLowerCase();
  const first = Math.min(
    ...terms.map((term) => lower.indexOf(term)).filter((index) => index >= 0),
  );
  const start =
    first > 40 && Number.isFinite(first)
      ? Math.max(0, body.lastIndexOf(" ", first - 30) + 1)
      : 0;
  const nextSpace = body.lastIndexOf(" ", start + 158);
  const end =
    body.length <= start + 158
      ? body.length
      : nextSpace > start + 100
        ? nextSpace
        : start + 158;
  return (
    (start ? "…" : "") + body.slice(start, end) + (end < body.length ? "…" : "")
  );
}

function appendHighlightedText(element, text, terms) {
  const normalized = text.toLowerCase();
  let offset = 0;
  while (offset < text.length) {
    let next = -1;
    let length = 0;
    for (const term of terms) {
      const position = normalized.indexOf(term, offset);
      if (
        position !== -1 &&
        (next === -1 ||
          position < next ||
          (position === next && term.length > length))
      ) {
        next = position;
        length = term.length;
      }
    }
    if (next === -1) {
      element.append(text.slice(offset));
      break;
    }
    if (next > offset) element.append(text.slice(offset, next));
    const mark = document.createElement("mark");
    mark.textContent = text.slice(next, next + length);
    element.append(mark);
    offset = next + length;
  }
}

function initializeSearch(updateLocation) {
  const button = document.querySelector("#search-open");
  const dialog = document.querySelector("#search-dialog");
  const query = document.querySelector("#search-query");
  const results = document.querySelector("#search-results");
  const feedback = document.querySelector("#search-feedback");
  let records;
  let renderFrame;

  function renderResults() {
    const value = query.value.trim();
    results.replaceChildren();
    if (!value) {
      feedback.textContent = "";
      return;
    }
    const terms = value.toLowerCase().split(/\s+/);
    const matches = findMatches(records, value);
    if (matches.length === 0) {
      feedback.textContent = "No results";
      return;
    }
    const limit = 15;
    feedback.textContent =
      matches.length > limit
        ? `Showing ${limit} of ${matches.length} results`
        : `${matches.length} ${matches.length === 1 ? "result" : "results"}`;
    for (const { record } of matches.slice(0, limit)) {
      const [anchor, , title, heading, body] = record;
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = "#" + anchor;
      appendHighlightedText(
        link,
        heading ? `${title} › ${heading}` : title,
        terms,
      );
      const snippet = document.createElement("p");
      appendHighlightedText(snippet, searchSnippet(body, terms), terms);
      item.append(link);
      if (body) item.append(snippet);
      results.append(item);
    }
  }

  function openSearch() {
    records ??= JSON.parse(
      document.querySelector("#search-index").content.textContent,
    );
    if (!dialog.open) dialog.showModal();
    query.focus();
    query.select();
  }

  button.hidden = false;
  button.addEventListener("click", openSearch);
  document
    .querySelector("#search-close")
    .addEventListener("click", () => dialog.close());
  query.addEventListener("input", () => {
    cancelAnimationFrame(renderFrame);
    renderFrame = requestAnimationFrame(renderResults);
  });
  query.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      cancelAnimationFrame(renderFrame);
      renderResults();
      results.querySelector("a")?.click();
    }
  });
  results.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    if (
      !link ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    )
      return;
    event.preventDefault();
    dialog.close();
    location.hash = link.hash;
    updateLocation(true);
  });
  document.addEventListener("keydown", (event) => {
    if (
      (event.ctrlKey || event.metaKey) &&
      !event.altKey &&
      event.key.toLowerCase() === "k"
    ) {
      event.preventDefault();
      openSearch();
    }
  });
}

for (const figure of document.querySelectorAll("[data-request-paths]")) {
  const controls = figure.querySelector(".tools");
  const map = figure.querySelector(".map");
  const captions = figure.querySelectorAll("[data-path-caption]");
  controls.hidden = false;
  controls.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-path]");
    if (!button) return;
    map.dataset.path = button.dataset.path;
    for (const item of controls.querySelectorAll("button[data-path]")) {
      item.setAttribute("aria-pressed", String(item === button));
    }
    for (const caption of captions)
      caption.hidden = caption.dataset.pathCaption !== button.dataset.path;
  });
}

initializeSearch(initializeNavigation());
