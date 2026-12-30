import { $ } from "./dom.js";

const TABS = ["download", "search", "presets", "history", "customize"];
const whenShown = {};

export function setUpTabs() {
  for (const name of TABS) {
    $(`tab-${name}`).addEventListener("click", () => showTab(name));
    $(`tab-${name}`).addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      // The tabs can be rearranged and hidden, so go by what's on the page.
      const shown = [...document.querySelectorAll("nav [role=tab]:not(.is-hidden)")];
      const next = shown[(shown.indexOf(event.currentTarget) + step + shown.length) % shown.length];
      next.click();
      next.focus();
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
  $("pages").scrollTop = 0;
  whenShown[name]?.();
}
