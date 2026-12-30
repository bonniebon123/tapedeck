import { formatDuration } from "./choices.js";
import { $, element, fillSelect, showError } from "./dom.js";

const REFRESH_EVERY = 400;
const FITS = { sure: "Good match", check: "Worth a check", poor: "No good match" };

let api;
let songs = [];
let matches = {}; // song id -> possible videos, best first
let picks = {}; // song id -> chosen video, or null to leave the song out
let reading = 0; // goes up with every link, so late answers can be ignored

export function setUpSongs(app) {
  api = app.api;
  $("check-songs").addEventListener("click", () => {
    render();
    $("songs-dialog").showModal();
  });
  $("songs-only-doubtful").addEventListener("change", render);
  $("songs-dialog").addEventListener("close", describe);
}

/** Songs the user swapped or left out. The rest are matched automatically. */
export const pickedSongs = () => ({ ...picks });

export function forgetSongs() {
  reading += 1;
  songs = [];
  matches = {};
  picks = {};
  $("songs-only-doubtful").checked = false;
  $("check-songs-line").hidden = true;
}

/** Start matching the songs of a Spotify link, and offer to check them. */
export async function loadSongs(url) {
  forgetSongs();
  const mine = reading;
  try {
    const found = await api.songs(url);
    if (mine !== reading) return;
    songs = found;
    $("check-songs-line").hidden = false;
    $("check-songs").textContent = songs.length === 1 ? "Check the match" : `Check ${songs.length} songs`;
    describe();
    while (mine === reading && Object.keys(matches).length < songs.length) {
      const known = Object.keys(matches).length;
      const latest = await api.matches(songs.map(({ id }) => id));
      if (mine !== reading) return;
      matches = latest;
      if (Object.keys(matches).length !== known) {
        describe();
        if ($("songs-dialog").open) render();
      }
      await new Promise((resolve) => setTimeout(resolve, REFRESH_EVERY));
    }
  } catch (error) {
    if (mine === reading) showError($("url-error"), error);
  }
}

const fitOf = ({ id }) => (id in matches ? (matches[id][0]?.fit ?? "poor") : null);

function describe() {
  const found = Object.keys(matches).length;
  const unique = new Set(songs.map(({ id }) => id)).size;
  const doubtful = songs.filter((song) => ["check", "poor"].includes(fitOf(song))).length;
  const left = songs.filter(({ id }) => picks[id] === null).length;
  const text = [
    found < unique ? `Matching, ${found} of ${unique}` : "All matched",
    doubtful && `${doubtful} to look at`,
    left && `${left} left out`,
  ].filter(Boolean).join(" · ");
  $("check-songs-status").textContent = text;
  $("songs-summary").textContent = text;
}

function render() {
  describe();
  const list = $("songs-list");
  const position = list.scrollTop;
  const only = $("songs-only-doubtful").checked;
  const shown = only ? songs.filter((song) => ["check", "poor"].includes(fitOf(song))) : songs;
  // Don't pull a menu out from under someone who's using it.
  if (list.contains(document.activeElement) && document.activeElement.tagName === "SELECT") return;
  list.replaceChildren(...shown.map(renderSong));
  list.scrollTop = position;
}

function renderSong(song) {
  const options = matches[song.id];
  const fit = fitOf(song);
  const suggested = fit && fit !== "poor" ? options[0].url : "";
  const chosen = picks[song.id] ?? suggested;

  const include = element("input", {
    type: "checkbox",
    checked: picks[song.id] !== null,
    ariaLabel: `Include ${song.name}`,
    onchange: () => {
      if (include.checked) delete picks[song.id];
      else picks[song.id] = null;
      describe();
    },
  });
  const status = element("span", {
    className: fit ? `fit-${fit}` : "",
    textContent: fit ? FITS[fit] : "Looking…",
  });
  const details = element(
    "p", { className: "muted" }, `${formatDuration(song.seconds)} · `, status,
  );
  const body = element("div", {}, element("p", { textContent: song.name }), details);
  const listen = element("button", {
    type: "button",
    className: "quiet",
    textContent: "Listen",
    ariaLabel: `Listen to the match for ${song.name}`,
    disabled: !chosen,
  });

  if (options?.length) {
    const select = element("select", { ariaLabel: `Video for ${song.name}` });
    const videos = options.map(({ url, title, by, seconds }) => ({
      value: url,
      label: `${title} – ${by} · ${formatDuration(seconds)}`,
    }));
    fillSelect(select, suggested ? videos : [{ value: "", label: "Choose a video" }, ...videos], chosen);
    select.addEventListener("change", () => {
      if (select.value) picks[song.id] = select.value;
      else delete picks[song.id];
      include.checked = true;
      listen.disabled = !select.value;
      describe();
    });
    listen.addEventListener("click", () => api.open_link(select.value));
    body.append(select);
  }
  return element("li", {}, include, body, listen);
}
