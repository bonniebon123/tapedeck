import { describeChoice, formatDuration } from "./choices.js";
import { $, element, fillSwitch, showError } from "./dom.js";
import { onTab, showTab } from "./tabs.js";

const PAGE = 15;
const KINDS = [
  { value: "videos", label: "Videos" },
  { value: "music", label: "Music" },
  { value: "playlists", label: "Playlists" },
];

let app;
let kind = "videos";
let query = "";
let searchNumber = 0;

export function setUpSearch(application) {
  app = application;
  const pick = (value) => {
    kind = value;
    if (query) search(PAGE);
  };
  fillSwitch($("search-kinds"), "search-kind", KINDS, kind, pick);
  $("search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    query = $("search-text").value.trim();
    if (query) search(PAGE);
  });
  $("search-more").addEventListener("click", () => {
    search($("search-results").childElementCount + PAGE);
  });
  onTab("search", () => {
    const place = app.settings.places[app.settings.place];
    $("search-choice").textContent = `Downloads as ${describeChoice(app.choice())} to ${place.name}.`;
    $("search-text").focus();
  });
}

async function search(count) {
  const mine = ++searchNumber;
  const more = count > PAGE;
  if (!more) $("search-results").replaceChildren();
  showError($("search-error"), null);
  $("search-more").hidden = !more;
  $("search-more").disabled = true;
  status(more ? "" : "Searching…");
  try {
    const results = await app.api.search(query, kind, count);
    if (mine !== searchNumber) return;
    status(results.length ? "" : `Nothing found for “${query}”.`);
    // Adding only the new rows keeps "Added" labels and the scroll position.
    const known = more ? $("search-results").childElementCount : 0;
    $("search-results").append(...results.slice(known).map(renderResult));
    $("search-more").hidden = results.length < count;
  } catch (error) {
    if (mine !== searchNumber) return;
    status("");
    showError($("search-error"), error);
  } finally {
    if (mine === searchNumber) $("search-more").disabled = false;
  }
}

function status(text) {
  $("search-status").textContent = text;
  $("search-status").hidden = !text;
}

function renderResult(result) {
  const title = element("button", {
    type: "button",
    className: "link item-title",
    textContent: result.title,
    title: "Open in Download",
    onclick: () => {
      showTab("download");
      app.openLink(result.url);
    },
  });
  const views = result.views && `${Intl.NumberFormat(undefined, { notation: "compact" }).format(result.views)} views`;
  const length = result.live ? "Live now" : formatDuration(result.seconds);
  const details = [result.by, length, views].filter(Boolean).join(" · ");
  const button = element("button", {
    type: "button",
    textContent: "Download",
    ariaLabel: `Download ${result.title}`,
    onclick: async () => {
      button.disabled = true;
      showError($("search-error"), null);
      try {
        await app.download(result.url, result.title);
        button.textContent = "Added";
      } catch (error) {
        button.disabled = false;
        showError($("search-error"), error);
      }
    },
  });
  const picture = element("img", { alt: "", loading: "lazy" });
  if (result.thumbnail) picture.src = result.thumbnail;
  return element(
    "li", {}, picture,
    element("div", {}, title, element("p", { className: "muted", textContent: details })),
    button,
  );
}
