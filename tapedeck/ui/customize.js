import { $, element, fillSelect, showError } from "./dom.js";
import { startEditing } from "./edit.js";
import {
  applyLook, coloursFromBackground, fields, isOldUi, look, readingProblem, standardWording, wordingOf, wordings,
} from "./look.js";
import { onTab } from "./tabs.js";

const MOST_STEPS = 100;
const SAME_STEP = 700; // changes to one thing this close together are undone together

let api;
let saved = [];
let saveTimer;
let undoSteps = [];
let redoSteps = [];
let lastChange = { what: null, when: 0 };
let fonts = [];
const refreshers = []; // bring each control up to date with the look

// Changing the look

/** Change parts of the look. It's shown at once, kept, and can be undone. */
export function changeLook(changes, what = Object.keys(changes).join()) {
  const now = Date.now();
  if (what !== lastChange.what || now - lastChange.when > SAME_STEP) {
    undoSteps = [...undoSteps, look].slice(-MOST_STEPS);
    redoSteps = [];
  }
  lastChange = { what, when: now };
  show({ ...look, ...changes });
}

function show(next) {
  const { window_corner: corner, window_opacity: opacity } = look;
  applyLook(next);
  if (corner !== next.window_corner || opacity !== next.window_opacity) {
    api.preview_window(next.window_corner, next.window_opacity);
  }
  refresh();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveNow, 250);
}

/** Write the look to the disk without waiting for the pause between changes. */
export async function saveNow() {
  clearTimeout(saveTimer);
  saveTimer = null;
  try {
    await api.save_look(look);
  } catch (error) {
    showError($("customize-error"), error);
  }
}

export const hasUnsaved = () => Boolean(saveTimer);

export function undo() {
  if (!undoSteps.length) return;
  redoSteps.push(look);
  lastChange = { what: null, when: 0 };
  show(undoSteps.pop());
}

export function redo() {
  if (!redoSteps.length) return;
  undoSteps.push(look);
  lastChange = { what: null, when: 0 };
  show(redoSteps.pop());
}

export function resetLook() {
  // theme.css can hide everything too, so it stays out of the way until the next start.
  $("user-theme").textContent = "";
  if (isOldUi()) return; // the look behind it isn't what they're looking at
  changeLook(structuredClone(fields.defaults), "reset");
}

function refresh() {
  $("undo").disabled = $("edit-undo").disabled = !undoSteps.length;
  $("redo").disabled = !redoSteps.length;
  for (const update of refreshers) update();
}

// The tab itself

export function setUpCustomize(app, data) {
  api = app.api;
  saved = data.saved_looks;
  $("undo").addEventListener("click", undo);
  $("redo").addEventListener("click", redo);
  $("edit-layout").addEventListener("click", startEditing);
  $("customize-sections").append(
    looksSection(),
    section("Background", backgroundControls()),
    section("Colors", colourControls()),
    section("Boxes and buttons", [
      slider("panel_opacity", "Opacity", "%"),
      slider("panel_blur", "Blur behind", "px"),
      slider("panel_corner", "Roundness", "px"),
      slider("panel_border_width", "Border", "px"),
      slider("panel_shadow", "Shadow", "%"),
      slider("panel_glow", "Glow", "px"),
      slider("control_corner", "Button roundness", "px"),
      slider("control_height", "Button height", "px"),
    ]),
    section("Window", [
      slider("window_corner", "Roundness", "px"),
      slider("window_border_width", "Border", "px"),
      colour("window_border", "Border color"),
      slider("window_opacity", "Opacity", "%"),
      pick("tabs_place", "Tabs", { top: "Top", left: "Left", bottom: "Bottom" }),
      pick("tabs_style", "Tab style", { auto: "Text", icons: "Icons", both: "Icons and text" }),
      flag("animations", "Animations"),
    ]),
    section("Text", [
      font("font", "Font"),
      slider("text_size", "Text size", "px"),
      font("heading_font", "Heading font"),
      slider("heading_size", "Heading size", "px"),
      slider("heading_weight", "Heading weight", "", "", 100),
      flag("caps", "Uppercase labels"),
      slider("gap", "Spacing", "px"),
    ]),
    section("Rename stuff", wordingControls()),
    element("div", { className: "buttons" },
      element("button", { type: "button", textContent: "Reset everything", onclick: resetLook }),
      element("button", { type: "button", textContent: "Switch to old UI", onclick: () => app.update({ old_ui: true }) })),
  );
  onTab("customize", async () => {
    if (!fonts.length) {
      fonts = await api.fonts();
      refresh();
    }
  });
  refresh();
}

function section(title, controls, open = false) {
  const details = element("details", { className: "panel group", open }, element("summary", { textContent: title }));
  details.append(element("div", { className: "settings" }, ...controls));
  return details;
}

/** One line: a name, a control, and a button to put it back that appears once it's changed. */
function setting(label, control, isDefault, reset, hint = "") {
  const back = element("button", {
    type: "button", className: "quiet reset", textContent: "Reset", ariaLabel: `Reset ${label}`, onclick: reset,
  });
  refreshers.push(() => { back.style.visibility = isDefault() ? "hidden" : ""; });
  const name = element("span", { textContent: label });
  if (hint) name.append(element("small", { className: "muted", textContent: hint }));
  return element("label", { className: "setting" }, name, control, back);
}

function field(name, label, control, hint) {
  const standard = fields.defaults[name];
  return setting(label, control, () => look[name] === standard, (event) => {
    event.preventDefault();
    changeLook({ [name]: standard }, `reset ${name}`);
  }, hint);
}

function slider(name, label, unit, hint, step = 1) {
  const { least, most } = fields.fields[name];
  const range = element("input", {
    type: "range", min: least, max: most, step,
    oninput: () => changeLook({ [name]: Number(range.value) }),
  });
  const value = element("output");
  refreshers.push(() => {
    range.value = look[name];
    value.textContent = look[name] + unit;
  });
  return field(name, label, element("span", { className: "slide" }, range, value), hint);
}

function colour(name, label) {
  const well = element("input", { type: "color", oninput: () => changeLook({ [name]: well.value }) });
  const code = element("input", {
    type: "text", className: "code", spellcheck: false, maxLength: 7, ariaLabel: `${label}, as a code`,
    onchange: () => {
      const value = `#${code.value.trim().replace("#", "").toLowerCase()}`;
      if (/^#[0-9a-f]{6}$/.test(value)) changeLook({ [name]: value });
      else refresh();
    },
  });
  refreshers.push(() => { well.value = code.value = look[name]; });
  return field(name, label, element("span", { className: "pair" }, well, code));
}

function pick(name, label, options) {
  const select = element("select", { onchange: () => changeLook({ [name]: select.value }) });
  fillSelect(select, Object.entries(options).map(([value, text]) => ({ value, label: text })), look[name]);
  refreshers.push(() => { select.value = look[name]; });
  return field(name, label, select);
}

function flag(name, label, hint) {
  const box = element("input", { type: "checkbox", onchange: () => changeLook({ [name]: box.checked }) });
  refreshers.push(() => { box.checked = look[name]; });
  return field(name, label, box, hint);
}

function font(name, label) {
  const select = element("select", { onchange: () => changeLook({ [name]: select.value }) });
  refreshers.push(() => {
    // The font of a shared look may not be installed here.
    const names = fonts.includes(look[name]) ? fonts : [look[name], ...fonts];
    if (select.options.length !== names.length) fillSelect(select, names.map((value) => ({ value, label: value })), look[name]);
    select.value = look[name];
  });
  return field(name, label, select);
}

function backgroundControls() {
  const attempt = async (action) => {
    showError($("customize-error"), null);
    try {
      await action();
    } catch (error) {
      showError($("customize-error"), error);
      $("customize-error").scrollIntoView({ block: "nearest" });
    }
  };
  const choose = element("button", {
    type: "button", textContent: "Choose image, GIF or video",
    onclick: () => attempt(async () => {
      const image = await api.choose_background();
      if (image) changeLook({ image });
    }),
  });
  const remove = element("button", {
    type: "button", className: "quiet", textContent: "Remove", onclick: () => changeLook({ image: "" }),
  });
  const match = element("button", {
    type: "button", textContent: "Get colors from it",
    onclick: () => attempt(async () => changeLook(await coloursFromBackground(), "match")),
  });
  const media = element("div", { className: "settings" },
    pick("image_fit", "Fit", { cover: "Fill", contain: "Fit", tile: "Tile" }),
    slider("image_zoom", "Zoom", "%"),
    slider("image_x", "Horizontal", "%"),
    slider("image_y", "Vertical", "%"),
    slider("image_blur", "Blur", "px"),
    slider("image_dim", "Darken", "%"),
    flag("motion", "Animate"),
    flag("motion_always", "Keep animating in the background", "Uses more CPU"));
  refreshers.push(() => { media.hidden = remove.hidden = match.hidden = !look.image; });
  return [
    element("div", { className: "buttons" }, choose, match, remove),
    media,
    colour("background", "Color"),
    colour("background_end", "Gradient to"),
    slider("background_angle", "Gradient angle", "°"),
  ];
}

function colourControls() {
  const problem = element("p", { className: "warning", role: "status" });
  refreshers.push(() => {
    problem.textContent = readingProblem();
    problem.hidden = !problem.textContent;
  });
  return [
    problem,
    colour("accent", "Accent"),
    colour("text", "Text"),
    colour("muted", "Gray text"),
    colour("panel", "Boxes"),
    colour("panel_border", "Box borders"),
    colour("control", "Buttons and inputs"),
  ];
}

function wordingControls() {
  return [...wordings().map(({ key, standard }) => {
    const box = element("input", {
      type: "text", maxLength: 200, oninput: () => changeWording(key, box.value),
    });
    refreshers.push(() => { if (document.activeElement !== box) box.value = wordingOf(key); });
    return setting(standard, box, () => wordingOf(key) === standard, (event) => {
      event.preventDefault();
      changeWording(key, standard);
    });
  })];
}

export function changeWording(key, text) {
  const texts = { ...look.texts, [key]: text };
  if (text === standardWording(key)) delete texts[key];
  changeLook({ texts }, `wording ${key}`);
}

// Saved and ready-made looks

function looksSection() {
  const list = element("ul", { className: "looks" });
  const name = element("input", { type: "text", maxLength: 60, placeholder: "Theme name", ariaLabel: "Name" });
  const attempt = async (action) => {
    showError($("customize-error"), null);
    try {
      await action();
      render();
    } catch (error) {
      showError($("customize-error"), error);
    }
  };
  const save = element("form", {
    className: "pair",
    onsubmit: (event) => {
      event.preventDefault();
      attempt(async () => {
        saved = await api.save_look_as(name.value, look);
        name.value = "";
      });
    },
  }, name, element("button", { type: "submit", textContent: "Save" }));
  const share = element("div", { className: "buttons" },
    element("button", {
      type: "button", textContent: "Import",
      onclick: () => attempt(async () => {
        const added = await api.import_look();
        if (!added) return;
        saved = added.saved;
        changeLook(structuredClone(added.entry.look), `look ${added.entry.name}`);
      }),
    }),
    element("button", {
      type: "button", textContent: "Export",
      onclick: () => attempt(() => api.export_look(name.value || "My theme", look)),
    }));

  function card(title, part, removable) {
    // Ready-made looks only bring colours and shapes. The layout and wording stay.
    const { layout, hidden, texts, image, ...values } = fields.defaults;
    const whole = removable ? part : { ...values, image: "", ...part };
    const sample = element("span", { className: "sample" }, element("i"), element("b"));
    Object.assign(sample.style, {
      background: `linear-gradient(${whole.background_angle}deg, ${whole.background}, ${whole.background_end})`,
      borderColor: whole.window_border,
      borderRadius: `${Math.min(14, whole.window_corner)}px`,
    });
    Object.assign(sample.firstChild.style, { background: whole.panel, borderRadius: `${whole.panel_corner / 3}px` });
    Object.assign(sample.lastChild.style, { background: whole.accent, borderRadius: `${whole.control_corner / 2}px` });
    if (whole.image) {
      api.background_link(whole.image).then((link) => {
        if (link && !/\.(mp4|webm|mov|m4v)$/.test(whole.image)) sample.style.background = `center / cover url("${link}")`;
      });
    }
    const use = element("button", {
      type: "button", className: "look", ariaLabel: `Use ${title}`,
      onclick: () => changeLook(structuredClone(whole), `look ${title}`),
    }, sample, element("span", { textContent: title }));
    const item = element("li", {}, use);
    if (removable) {
      item.append(element("button", {
        type: "button", className: "quiet", textContent: "Remove", ariaLabel: `Remove ${title}`,
        onclick: () => attempt(async () => { saved = await api.remove_look(title); }),
      }));
    }
    return item;
  }

  function render() {
    list.replaceChildren(
      ...saved.map((entry) => card(entry.name, entry.look, true)),
      ...fields.ready_made.map((entry) => card(entry.name, entry.look, false)),
    );
  }
  render();
  return section("Themes", [list, save, share], true);
}
