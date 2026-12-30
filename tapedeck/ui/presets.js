import { describeChoice, fillQuality, formatOptions } from "./choices.js";
import { $, element, fillSelect, showError } from "./dom.js";
import { onTab, showTab } from "./tabs.js";

let app;
let editing = null; // position of the preset being changed, or null for a new one

export function setUpPresets(application) {
  app = application;
  const dialog = $("preset-dialog");
  $("new-preset").addEventListener("click", () => openDialog(null));
  $("preset-kind").addEventListener("change", () => fillFormats());
  $("preset-format").addEventListener("change", () => fillQualities());
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.querySelector("form").addEventListener("submit", save);
  onTab("presets", render);
}

function render() {
  const { presets } = app.settings;
  $("presets-empty").hidden = presets.length > 0;
  $("preset-list").replaceChildren(
    ...presets.map((preset, index) => {
      const place = preset.place ? ` to ${preset.place.name}` : "";
      const action = (label, onclick, className = "quiet") => element("button", {
        type: "button", className, textContent: label, ariaLabel: `${label} ${preset.name}`, onclick,
      });
      return element(
        "li", {},
        element(
          "div", {},
          element("p", { className: "item-title", textContent: preset.name }),
          element("p", { className: "muted", textContent: describeChoice(preset) + place }),
        ),
        element(
          "span", { className: "entry-actions" },
          action("Remove", () => change(presets.filter((_, other) => other !== index))),
          action("Edit", () => openDialog(index)),
          action("Use", () => use(preset), ""),
        ),
      );
    }),
  );
}

async function change(presets) {
  showError($("presets-error"), null);
  try {
    await app.update({ presets });
    render();
  } catch (error) {
    showError($("presets-error"), error);
  }
}

async function use({ kind, format, quality, place }) {
  const changes = { kind, [`${kind}_format`]: format, [`${kind}_quality`]: quality };
  if (place) {
    const { places } = app.settings;
    const known = places.findIndex((other) => samePlace(other, place));
    // The place may have been removed since. Bring it back.
    if (known < 0) changes.places = [...places, place];
    changes.place = known < 0 ? places.length : known;
  }
  showError($("presets-error"), null);
  try {
    await app.update(changes);
    showTab("download");
  } catch (error) {
    showError($("presets-error"), error);
  }
}

const samePlace = (a, b) => a.path === b.path && a.newest === b.newest && a.sort_by === b.sort_by;

function placeChoices(preset) {
  const { places } = app.settings;
  const missing = preset?.place && !places.some((place) => samePlace(place, preset.place));
  return missing ? [...places, preset.place] : places;
}

let places = []; // what the menu in the dialog offers

function openDialog(index) {
  editing = index;
  const { settings } = app;
  const current = settings.presets[index];
  const start = current ?? { name: "", ...app.choice(), place: null };
  places = placeChoices(current);

  $("preset-title").textContent = current ? "Edit preset" : "New preset";
  $("preset-name").value = start.name;
  $("preset-kind").value = start.kind;
  fillFormats(start.format, start.quality);
  const chosen = start.place ? places.findIndex((place) => samePlace(place, start.place)) : -1;
  fillSelect(
    $("preset-place"),
    [{ value: -1, label: "Whatever is picked in Download" },
      ...places.map((place, position) => ({ value: position, label: place.name }))],
    chosen,
  );
  showError($("preset-error"), null);
  $("preset-dialog").showModal();
}

function fillFormats(format, quality = 0) {
  const options = formatOptions($("preset-kind").value);
  fillSelect($("preset-format"), options, format ?? options[0].value);
  fillQualities(quality);
}

function fillQualities(quality = 0) {
  fillQuality($("preset-quality"), $("preset-kind").value, $("preset-format").value, quality);
}

async function save(event) {
  event.preventDefault();
  const preset = {
    kind: $("preset-kind").value,
    format: $("preset-format").value,
    quality: Number($("preset-quality").value),
    place: places[Number($("preset-place").value)] ?? null,
  };
  preset.name = $("preset-name").value.trim() || describeChoice(preset);
  const presets = [...app.settings.presets];
  presets.splice(editing ?? presets.length, editing === null ? 0 : 1, preset);
  try {
    await app.update({ presets });
    $("preset-dialog").close();
    render();
  } catch (error) {
    showError($("preset-error"), error);
  }
}
