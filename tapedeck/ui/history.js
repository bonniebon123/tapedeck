import { describeChoice, formatDate } from "./choices.js";
import { $, element, showError } from "./dom.js";
import { watchDownloads } from "./downloads.js";
import { playButton, refreshOverview } from "./overview.js";
import { onTab, showTab } from "./tabs.js";

let app;

export function setUpHistory(application) {
  app = application;
  $("history-on").addEventListener("change", () => attempt(async () => {
    await app.update({ history: $("history-on").checked });
    await render();
  }));
  $("history-clear").addEventListener("click", () => {
    // Asks once more in place, since this can't be undone.
    const button = $("history-clear");
    if (button.dataset.sure) {
      attempt(async () => {
        await app.api.history_clear();
        await render();
      });
      return;
    }
    button.dataset.sure = "yes";
    button.textContent = "Are you sure?";
  });
  onTab("history", () => attempt(render));
}

async function attempt(action) {
  showError($("history-error"), null);
  try {
    await action();
  } catch (error) {
    showError($("history-error"), error);
  }
}

async function render() {
  const entries = await app.api.history();
  const on = app.settings.history;
  refreshOverview();
  $("history-on").checked = on;
  $("history-clear").disabled = entries.length === 0;
  $("history-clear").textContent = "Clear history";
  delete $("history-clear").dataset.sure;
  $("history-empty").hidden = entries.length > 0;
  $("history-empty").textContent = on ? "No downloads yet" : "History is off";
  $("history-list").replaceChildren(...entries.map(renderEntry));
}

function renderEntry(entry) {
  const action = (label, onclick) => element("button", {
    type: "button",
    className: "quiet",
    textContent: label,
    ariaLabel: `${label}: ${entry.title}`,
    onclick: () => attempt(onclick),
  });
  const amount = entry.files.length > 1 && `${entry.files.length} files`;
  const details = [formatDate(entry.when), describeChoice(entry), amount].filter(Boolean).join(", ");
  return element(
    "li", { className: "with-picture" },
    playButton(entry),
    element(
      "div", {},
      element("p", { className: "item-title", textContent: entry.title }),
      element("p", { className: "muted", textContent: details }),
      element("p", { className: "muted path", textContent: entry.folder }),
    ),
    element(
      "span", { className: "entry-actions" },
      action("Remove", async () => {
        await app.api.history_remove(entry.id);
        await render();
      }),
      action("Show", () => app.api.history_show(entry.id)),
      action("Download again", async () => {
        await app.api.history_again(entry.id);
        showTab("download");
        watchDownloads();
      }),
    ),
  );
}
