import { $ } from "./dom.js";

const TABS = ["download", "search", "presets", "history"];
const whenShown = {};

export function setUpTabs() {
  for (const [index, name] of TABS.entries()) {
    $(`tab-${name}`).addEventListener("click", () => showTab(name));
    $(`tab-${name}`).addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      const next = TABS[(index + step + TABS.length) % TABS.length];
      showTab(next);
      $(`tab-${next}`).focus();
    });
  }
  showTab("download");
}

/** Run something every time a tab is opened. */
export function onTab(name, action) {
  whenShown[name] = action;
}

export function showTab(name) {
  for (const other of TABS) {
    const selected = other === name;
    $(`page-${other}`).hidden = !selected;
    $(`tab-${other}`).ariaSelected = String(selected);
    $(`tab-${other}`).tabIndex = selected ? 0 : -1;
  }
  whenShown[name]?.();
}
