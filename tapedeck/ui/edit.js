/** Moving, hiding and renaming things on the page itself. */
import { $, fillSelect } from "./dom.js";
import { changeLook, changeWording, undo } from "./customize.js";
import { fields, itemNode, look, readLayout, wordingOf, zones } from "./look.js";
import { showTab } from "./tabs.js";

const DRAG_AFTER = 5; // pixels; less than this is a click
const ZONE_NAMES = {
  "titlebar-left": "Title bar left",
  "titlebar-right": "Title bar right",
  "link-buttons": "Next to link box",
  "action-buttons": "Next to download button",
  footer: "Bottom",
  main: "Left column",
  side: "Right column",
};

let selected = null; // { item, key } of what was clicked
let grab = null;

export const isEditing = () => document.body.classList.contains("editing");

export function setUpEditing() {
  // Capture, so that buttons being moved don't also do their job.
  for (const type of ["click", "submit", "change"]) {
    document.addEventListener(type, (event) => {
      if (!isEditing() || event.target.closest("#edit-bar")) return;
      event.preventDefault();
      event.stopPropagation();
    }, true);
  }
  document.addEventListener("pointerdown", onDown, true);
  document.addEventListener("pointermove", onMove, true);
  document.addEventListener("pointerup", onUp, true);
  document.addEventListener("pointercancel", onUp, true);

  $("edit-done").addEventListener("click", stopEditing);
  $("edit-undo").addEventListener("click", () => {
    undo();
    select(null);
  });
  $("edit-reset").addEventListener("click", () => {
    const { layout, hidden } = structuredClone(fields.defaults);
    changeLook({ layout, hidden });
    select(null);
  });
  $("edit-text").addEventListener("input", () => changeWording(selected.key, $("edit-text").value));
  $("edit-hide").addEventListener("click", () => {
    const { item } = selected;
    const hidden = look.hidden.includes(item)
      ? look.hidden.filter((other) => other !== item)
      : [...look.hidden, item];
    changeLook({ hidden }, `hide ${item} ${hidden.length}`);
    renderBar();
  });
  $("edit-zone").addEventListener("change", () => {
    const layout = structuredClone(look.layout);
    layout[zoneOf(selected.item)] = layout[zoneOf(selected.item)].filter((other) => other !== selected.item);
    layout[$("edit-zone").value].push(selected.item);
    changeLook({ layout }, `move ${Date.now()}`);
    renderBar();
  });
  $("edit-back").addEventListener("click", () => step(-1));
  $("edit-forward").addEventListener("click", () => step(1));
}

export function startEditing() {
  showTab("download");
  document.body.classList.add("editing");
  $("edit-bar").hidden = false;
  select(null);
}

export function stopEditing() {
  select(null);
  document.body.classList.remove("editing");
  $("edit-bar").hidden = true;
}

const zoneOf = (item) => Object.keys(look.layout).find((zone) => look.layout[zone].includes(item));
const kindOf = (item) => fields.zones[zoneOf(item)].kind;

function step(by) {
  const layout = structuredClone(look.layout);
  const items = layout[zoneOf(selected.item)];
  const from = items.indexOf(selected.item);
  const to = from + by;
  if (to < 0 || to >= items.length) return;
  [items[from], items[to]] = [items[to], items[from]];
  changeLook({ layout }, `move ${Date.now()}`);
  renderBar();
}

function onDown(event) {
  if (!isEditing() || event.button !== 0) return;
  const node = event.target.closest("[data-item]");
  if (!node || event.target.closest("#edit-bar")) return;
  event.preventDefault();
  grab = { node, x: event.clientX, y: event.clientY, words: event.target.closest("[data-text], [data-text-placeholder]"), moving: false };
}

function onMove(event) {
  if (!grab) return;
  if (!grab.moving) {
    if (Math.hypot(event.clientX - grab.x, event.clientY - grab.y) < DRAG_AFTER) return;
    grab.moving = true;
    grab.node.classList.add("moving");
    document.body.classList.add("moving-something");
  }
  const kind = kindOf(grab.node.dataset.item);
  const zone = zoneAt(event.clientX, event.clientY, kind);
  if (!zone) return;
  const others = [...zone.children].filter((child) => child !== grab.node && child.offsetParent);
  const before = others.find((child) => comesAfter(child.getBoundingClientRect(), event, zone));
  if (before ? grab.node.nextElementSibling !== before || grab.node.parentElement !== zone : zone.lastElementChild !== grab.node) {
    zone.insertBefore(grab.node, before ?? null);
  }
}

function zoneAt(x, y, kind) {
  const fits = zones().filter((zone) => fields.zones[zone.dataset.zone].kind === kind && zone.offsetParent);
  const distance = (zone) => {
    const box = zone.getBoundingClientRect();
    return Math.hypot(Math.max(box.left - x, 0, x - box.right), Math.max(box.top - y, 0, y - box.bottom));
  };
  return fits.reduce((best, zone) => (!best || distance(zone) < distance(best) ? zone : best), null);
}

function comesAfter(box, { clientX, clientY }, zone) {
  const sideways = getComputedStyle(zone).flexDirection.startsWith("row");
  if (!sideways) return clientY < box.top + box.height / 2;
  return clientY < box.top || (clientY <= box.bottom && clientX < box.left + box.width / 2);
}

function onUp() {
  if (!grab) return;
  const { node, moving, words } = grab;
  grab = null;
  node.classList.remove("moving");
  document.body.classList.remove("moving-something");
  if (moving) {
    changeLook({ layout: readLayout() }, `move ${Date.now()}`);
    select(node.dataset.item);
  } else {
    // Clicking a word inside a panel is about that word. Otherwise use the button's own.
    const inside = words && node.contains(words) ? words : node.querySelector(":scope > [data-text]");
    select(node.dataset.item, inside?.dataset.text ?? inside?.dataset.textPlaceholder);
  }
}

function select(item, key = null) {
  document.querySelector(".selected")?.classList.remove("selected");
  if (item) itemNode(item).classList.add("selected");
  selected = item ? { item, key: key ?? itemNode(item).querySelector(":scope > [data-text]")?.dataset.text ?? null } : null;
  renderBar();
}

function renderBar() {
  $("edit-tools").hidden = !selected;
  if (!selected) {
    $("edit-name").textContent = "Drag to move, click to rename or hide";
    return;
  }
  const { item, key } = selected;
  $("edit-name").textContent = itemNode(item).dataset.name;
  $("edit-text").hidden = !key;
  if (key) $("edit-text").value = wordingOf(key);
  const kind = kindOf(item);
  const places = Object.keys(fields.zones).filter((zone) => fields.zones[zone].kind === kind);
  $("edit-zone").hidden = places.length < 2;
  fillSelect($("edit-zone"), places.map((value) => ({ value, label: ZONE_NAMES[value] })), zoneOf(item));
  $("edit-hide").hidden = fields.always_shown.includes(item);
  $("edit-hide").textContent = look.hidden.includes(item) ? "Show" : "Hide";
}
