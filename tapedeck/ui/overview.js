/** The numbers and recent downloads on the first tab. */
import { $, element, showError } from "./dom.js";
import { icon } from "./icons.js";
import { play } from "./player.js";

const POINTS = 40;
const speeds = Array(POINTS).fill(0);
let app;

export function setUpOverview(application) {
  app = application;
  refreshOverview();
}

export async function refreshOverview() {
  const { free, recent } = await app.api.overview(app.settings.places[app.settings.place]);
  const gigabytes = free / 1024 ** 3;
  $("free").textContent = free === null ? "–" : gigabytes.toFixed(gigabytes < 10 ? 1 : 0);
  $("recent").classList.toggle("is-empty", !recent.length);
  $("recent-list").replaceChildren(...recent.map((entry) => element("li", {}, playButton(entry))));
}

/** A picture that plays the entry when it's clicked. */
export function playButton(entry) {
  const button = element("button", {
    type: "button",
    className: "picture",
    title: entry.title,
    ariaLabel: `Play ${entry.title}`,
    onclick: async () => {
      try {
        await play("history", entry.id, entry.picture);
      } catch (error) {
        showError($("download-error"), error);
        showError($("history-error"), error);
      }
    },
  });
  if (entry.picture) button.append(element("img", { src: entry.picture, alt: "", loading: "lazy" }));
  button.append(icon(entry.picture || entry.kind === "video" ? "play" : "note"));
  return button;
}

/** Add a point to the speed graph, in bytes per second. */
export function showSpeed(speed) {
  speeds.push(speed);
  speeds.shift();
  const most = Math.max(1e6, ...speeds);
  $("speed").textContent = (speed / 1e6).toFixed(speed && speed < 1e7 ? 1 : 0);
  $("speed-graph").firstElementChild.setAttribute(
    "points", speeds.map((value, i) => `${(i * 120) / (POINTS - 1)},${27 - (value / most) * 25}`).join(" "),
  );
}
