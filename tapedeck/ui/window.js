/** The title bar, mini mode, keyboard shortcuts and messages from outside the page. */
import { redo, resetLook, saveNow, undo, hasUnsaved } from "./customize.js";
import { $, element, showError } from "./dom.js";
import { isEditing, stopEditing } from "./edit.js";
import { isOldUi, isWindowVisible, setWindowActive, setWindowVisible } from "./look.js";
import { watchDownloads } from "./downloads.js";
import { showTab } from "./tabs.js";

const EDGES = ["n", "e", "s", "w", "ne", "se", "sw", "nw"];
const SHORTCUTS = [
  ["Ctrl+1-5", "Switch tabs"],
  ["Ctrl+L", "Link box"],
  ["Ctrl+Enter", "Download"],
  ["Ctrl+F", "Search"],
  ["Ctrl+M", "Mini mode"],
  ["Ctrl+T", "Pin on top"],
  ["Ctrl+,", "Settings"],
  ["Ctrl+Z, Ctrl+Y", "Undo / redo"],
  ["Ctrl+Alt+R", "Reset theme"],
];

let app;
let pinned = false;
let mini = false;
let offered = "";

export function setUpWindow(application, data) {
  app = application;
  setPinned(data.pinned);

  $("minimize").addEventListener("click", () => app.api.minimize_window());
  $("maximize").addEventListener("click", toggleMaximize);
  for (const id of ["close", "mini-close"]) $(id).addEventListener("click", close);
  for (const id of ["pin", "mini-pin"]) $(id).addEventListener("click", togglePin);
  $("go-mini").addEventListener("click", () => setMini(true));
  $("mini-back").addEventListener("click", () => setMini(false));
  $("mini-form").addEventListener("submit", downloadFromMini);
  $("quit-anyway").addEventListener("click", () => app.api.quit());
  $("closing-dialog").addEventListener("close", () => app.api.keep_open());
  $("shortcuts").append(...SHORTCUTS.flatMap(([keys, what]) => [
    element("dt", {}, element("kbd", { textContent: keys })), element("dd", { textContent: what }),
  ]));

  setUpDragging();
  document.addEventListener("keydown", onKey);
  window.addEventListener("tapedeck", ({ detail }) => onMessage(detail));
  document.addEventListener("visibilitychange", () => setWindowVisible(!document.hidden));
  $("toast-close").addEventListener("click", () => { $("toast").hidden = true; });
  $("toast-open").addEventListener("click", () => {
    $("toast").hidden = true;
    app.takeLink(offered);
  });
  $("toast-download").addEventListener("click", async () => {
    try {
      await app.download(offered, "");
      $("toast").hidden = true;
    } catch (error) {
      $("toast-text").textContent = error.message;
    }
  });
}

function setUpDragging() {
  let start = null;
  for (const bar of document.querySelectorAll("[data-drag]")) {
    bar.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || isEditing() || event.target.closest("button, input")) return;
      if (event.detail === 2 || (start && event.timeStamp - start.time < 350)) {
        start = null;
        if (!mini) toggleMaximize();
        return;
      }
      start = { x: event.clientX, y: event.clientY, time: event.timeStamp };
    });
  }
  document.addEventListener("pointermove", (event) => {
    if (!start || !event.buttons) return;
    if (Math.hypot(event.clientX - start.x, event.clientY - start.y) < 3) return;
    start = null;
    app.api.drag_window(); // follows the mouse until the button is let go
  });

  $("edges").append(...EDGES.map((edge) => {
    const strip = element("i", { className: `edge ${edge}` });
    strip.addEventListener("pointerdown", (event) => {
      event.preventDefault();
      app.api.resize_window(edge);
    });
    return strip;
  }));
}

async function toggleMaximize() {
  document.body.classList.toggle("maximized", await app.api.maximize_window());
}

async function close() {
  if (hasUnsaved()) await saveNow();
  app.api.close_window();
}

function setPinned(on) {
  pinned = on;
  for (const id of ["pin", "mini-pin"]) $(id).ariaPressed = String(on);
}

async function togglePin() {
  await app.api.pin_window(!pinned);
  setPinned(!pinned);
}

export async function setMini(on) {
  if (on === mini || (on && isOldUi())) return;
  mini = on;
  if (on) {
    stopEditing();
    for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  }
  document.body.classList.remove("maximized");
  document.body.classList.toggle("is-mini", on);
  $("app").hidden = on;
  $("mini").hidden = !on;
  await app.api.mini_window(on);
  if (on) $("mini-url").focus();
}

async function downloadFromMini(event) {
  event.preventDefault();
  const url = $("mini-url").value.trim();
  if (!url) return;
  try {
    await app.download(url, "");
    $("mini-url").value = "";
  } catch (error) {
    $("mini-status").textContent = error.message;
  }
}

/** Keep the mini window's line up to date. */
export function showMiniStatus(downloads) {
  const active = downloads.filter(({ state }) => state === "working" || state === "queued");
  const latest = downloads[0];
  $("mini-progress").value = active.length ? active.reduce((sum, { percent }) => sum + percent, 0) / active.length : 0;
  if (active.length) {
    const more = active.length > 1 ? ` (+${active.length - 1})` : "";
    $("mini-status").textContent = `${Math.floor(active[0].percent)}% ${active[0].title}${more}`;
  } else {
    $("mini-status").textContent = latest ? `${latest.stage}: ${latest.title}` : "Ready";
  }
}

/** Let the page sleep once the window is out of sight, unless it's playing something. */
function restSoon() {
  const media = $("player-media");
  if (media.paused || media.ended) app.api.rest_window();
  else for (const event of ["pause", "ended"]) media.addEventListener(event, () => !isWindowVisible() && restSoon(), { once: true });
}

function onMessage(detail) {
  if (detail.kind === "visible") {
    setWindowVisible(detail.on);
    if (detail.on) watchDownloads();
    else restSoon();
  }
  if (detail.kind === "active") setWindowActive(detail.on);
  if (detail.kind === "restored") document.body.classList.remove("maximized");
  if (detail.kind === "closing") {
    setMini(false);
    if (!$("closing-dialog").open) $("closing-dialog").showModal();
  }
  if (detail.kind === "link") {
    if (mini) {
      $("mini-url").value = detail.url;
      return;
    }
    offered = detail.url;
    $("toast-text").textContent = `Copied ${detail.url}`;
    $("toast").hidden = false;
  }
}

function onKey(event) {
  const typing = event.target.matches("input[type=text], input[type=number], textarea");
  if (event.key === "Escape" && isEditing()) return stopEditing();
  if (!event.ctrlKey) return;
  const key = event.key.toLowerCase();
  const run = (action) => {
    event.preventDefault();
    action();
  };
  if (event.altKey) {
    if (key === "r") run(resetLook);
    return;
  }
  if (key === "m") return run(() => setMini(!mini));
  if (key === "t") return run(togglePin);
  if (mini || document.querySelector("dialog[open]")) return;
  const customizing = isEditing() || !$("page-customize").hidden;
  if (key === "z" && customizing && !typing) return run(event.shiftKey ? redo : undo);
  if (key === "y" && customizing && !typing) return run(redo);
  if (isEditing()) return;
  if (/^[1-9]$/.test(key)) {
    const tab = [...document.querySelectorAll("nav [role=tab]:not(.is-hidden)")][key - 1];
    if (tab) run(() => tab.click());
  } else if (key === "l") {
    run(() => {
      showTab("download");
      $("url").select();
    });
  } else if (key === "f") run(() => showTab("search"));
  else if (key === ",") run(() => $("open-settings").click());
  else if (key === "enter") {
    run(() => {
      showError($("download-error"), null);
      showTab("download");
      $("form").requestSubmit();
    });
  }
}
