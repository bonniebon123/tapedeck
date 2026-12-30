import { $, element, showError } from "./dom.js";
import { applyTheme, currentAccent } from "./theme.js";

export function setUpSettings(api, settings) {
  const dialog = $("settings-dialog");
  const form = dialog.querySelector("form");
  let accent = "";
  let places = [];

  // Colours change live while the dialog is open, and go back on cancel.
  const preview = () => applyTheme({ appearance: $("appearance").value, accent });

  function renderPlaces() {
    $("place-list").replaceChildren(
      ...places.map((place) => {
        const remove = element("button", {
          type: "button",
          className: "quiet",
          textContent: "Remove",
          ariaLabel: `Remove ${place.name}`,
          disabled: places.length === 1,
          onclick: () => {
            places = places.filter((other) => other !== place);
            renderPlaces();
          },
        });
        const path = element("p", { className: "muted path", textContent: place.path });
        return element("li", {}, element("div", {}, element("p", { textContent: place.name }), path), remove);
      }),
    );
  }

  $("open-settings").addEventListener("click", () => {
    const current = settings.get();
    accent = current.accent;
    places = [...current.places];
    $("appearance").value = current.appearance;
    $("accent").value = currentAccent();
    $("filename").value = current.filename;
    $("parallel").value = current.parallel;
    $("sign-in-from").value = current.sign_in_from;
    $("embed-thumbnail").checked = current.embed_thumbnail;
    $("embed-metadata").checked = current.embed_metadata;
    $("list-folders").checked = current.list_folders;
    $("check-updates").checked = current.check_updates;
    showError($("settings-error"), null);
    renderPlaces();
    dialog.showModal();
    dialog.scrollTop = 0;
  });

  $("appearance").addEventListener("change", preview);
  $("accent").addEventListener("input", () => {
    accent = $("accent").value;
    preview();
  });
  $("reset-accent").addEventListener("click", () => {
    accent = "";
    preview();
    $("accent").value = currentAccent();
  });
  $("open-config").addEventListener("click", () => api.open_config());
  $("open-licenses").addEventListener("click", () => api.open_licenses());
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => applyTheme(settings.get()));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const current = settings.get();
    const selected = places.indexOf(current.places[current.place]);
    try {
      await settings.update({
        appearance: $("appearance").value,
        accent,
        filename: $("filename").value.trim(),
        parallel: Number($("parallel").value),
        sign_in_from: $("sign-in-from").value,
        embed_thumbnail: $("embed-thumbnail").checked,
        embed_metadata: $("embed-metadata").checked,
        list_folders: $("list-folders").checked,
        check_updates: $("check-updates").checked,
        places,
        place: Math.max(0, selected),
      });
      dialog.close();
    } catch (error) {
      showError($("settings-error"), error);
    }
  });
}
