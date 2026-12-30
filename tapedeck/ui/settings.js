import { $, element, showError } from "./dom.js";

export function setUpSettings(api, settings) {
  const dialog = $("settings-dialog");
  const form = dialog.querySelector("form");
  let places = [];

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
    places = [...current.places];
    $("filename").value = current.filename;
    $("parallel").value = current.parallel;
    $("sign-in-from").value = current.sign_in_from;
    $("embed-thumbnail").checked = current.embed_thumbnail;
    $("embed-metadata").checked = current.embed_metadata;
    $("list-folders").checked = current.list_folders;
    $("old-ui").checked = current.old_ui;
    $("notify").checked = current.notify;
    $("tray-on-close").checked = current.tray_on_close;
    $("clipboard").checked = current.clipboard;
    $("check-updates").checked = current.check_updates;
    showError($("settings-error"), null);
    renderPlaces();
    dialog.showModal();
    dialog.scrollTop = 0;
  });

  $("open-config").addEventListener("click", () => api.open_config());
  $("open-licenses").addEventListener("click", () => api.open_licenses());
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const current = settings.get();
    const selected = places.indexOf(current.places[current.place]);
    try {
      await settings.update({
        filename: $("filename").value.trim(),
        parallel: Number($("parallel").value),
        sign_in_from: $("sign-in-from").value,
        embed_thumbnail: $("embed-thumbnail").checked,
        embed_metadata: $("embed-metadata").checked,
        list_folders: $("list-folders").checked,
        old_ui: $("old-ui").checked,
        notify: $("notify").checked,
        tray_on_close: $("tray-on-close").checked,
        clipboard: $("clipboard").checked,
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
