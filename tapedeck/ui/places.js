import { $, showError } from "./dom.js";

/** The dialog for adding a folder, or a "most recent folder in…" place. */
export function setUpPlaceDialog(api, settings) {
  const dialog = $("place-dialog");
  const form = dialog.querySelector("form");
  let nameEdited = false;
  let checkNumber = 0;

  const read = () => ({
    name: $("new-name").value.trim(),
    path: $("new-path").value.trim(),
    newest: form.elements.target.value === "newest",
    sort_by: $("new-sort").value,
  });

  async function refresh() {
    const number = ++checkNumber;
    const place = read();
    $("sort-field").hidden = !place.newest;
    $("save-place").disabled = !place.path;
    $("new-resolved").textContent = "";
    showError($("place-error"), null);
    if (!nameEdited) $("new-name").value = suggestName(place);
    if (!place.path) return;

    try {
      const folder = await api.locate(place);
      if (number === checkNumber && place.newest) {
        $("new-resolved").textContent = `Right now that's ${folder}`;
      }
    } catch (error) {
      if (number === checkNumber) showError($("place-error"), error);
    }
  }

  async function browse() {
    const folder = await api.choose_folder();
    if (!folder) return;
    $("new-path").value = folder;
    refresh();
  }

  $("add-place").addEventListener("click", () => {
    form.reset();
    nameEdited = false;
    refresh();
    dialog.showModal();
  });
  $("browse").addEventListener("click", browse);
  $("new-name").addEventListener("input", () => { nameEdited = true; });
  for (const id of ["new-path", "new-sort"]) $(id).addEventListener("input", refresh);
  for (const radio of form.elements.target) radio.addEventListener("change", refresh);
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const place = read();
    const { places } = settings.get();
    try {
      // An empty parent folder is fine to add; a missing folder is not.
      await api.locate({ ...place, newest: false });
      await settings.update({ places: [...places, place], place: places.length });
      dialog.close();
    } catch (error) {
      showError($("place-error"), error);
    }
  });
}

function suggestName({ path, newest }) {
  const folder = path.split(/[\\/]/).filter(Boolean).at(-1) ?? "";
  return folder && newest ? `Most recent in ${folder}` : folder;
}
