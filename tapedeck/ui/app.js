import { catalog, fillQuality, formatDate, formatDuration, formatOptions } from "./choices.js";
import { setUpCustomize } from "./customize.js";
import { $, fillSelect, fillSwitch, showError } from "./dom.js";
import { setUpDownloads, watchDownloads } from "./downloads.js";
import { setUpDrop } from "./drop.js";
import { setUpEditing } from "./edit.js";
import { setUpHistory } from "./history.js";
import { drawIcons } from "./icons.js";
import { isOldUi, setUpLook, useOldUi } from "./look.js";
import { refreshOverview, setUpOverview } from "./overview.js";
import { setUpPlaceDialog } from "./places.js";
import { setUpPlayer } from "./player.js";
import { setUpPresets } from "./presets.js";
import { setUpSearch } from "./search.js";
import { setUpSettings } from "./settings.js";
import { forgetSongs, loadSongs, pickedSongs, setUpSongs } from "./songs.js";
import { setUpTabs, showTab } from "./tabs.js";
import { setUpUpdates } from "./updates.js";
import { setMini, setUpWindow } from "./window.js";

const LOOKUP_DELAY = 400;

let settings;
let video = null; // what the current link points to, once looked up
let audioOnly = false; // Spotify links have no video to offer
let api;
let lookupTimer;
let lookupNumber = 0;

/** What the other tabs need from this one. */
const app = {
  get api() { return api; },
  get settings() { return settings; },
  update: updateSettings,
  choice: () => choiceFor(settings.kind),
  openLink,
  takeLink,
  async download(url, title) {
    const kind = isSpotify(url) ? "audio" : settings.kind;
    await api.download(url, title, choiceFor(kind), currentPlace());
    watchDownloads();
  },
};

async function start() {
  api = window.pywebview.api;
  const data = await api.start();
  settings = data.settings;
  Object.assign(catalog, {
    formats: data.formats,
    resolutions: data.resolutions,
    bitrates: data.bitrates,
  });

  drawIcons();
  setUpLook(api, data);
  $("user-theme").textContent = data.theme;
  $("ffmpeg-missing").hidden = data.ffmpeg;
  $("versions").textContent = `Tapedeck ${data.version}, yt-dlp ${data.ytdlp}`;

  const store = { get: () => settings, update: updateSettings };
  setUpPlaceDialog(api, store);
  setUpSettings(api, store);
  setUpPlayer(app);
  setUpOverview(app);
  setUpDownloads(api);
  setUpCustomize(app, data);
  setUpEditing();
  setUpWindow(app, data);
  setUpSongs(app);
  setUpSearch(app);
  setUpPresets(app);
  setUpHistory(app);
  setUpUpdates(app);
  setUpTabs();
  setUpDrop(takeLink);

  $("url").addEventListener("input", onLinkChanged);
  $("quality").addEventListener("change", () =>
    remember({ [`${currentKind()}_quality`]: Number($("quality").value) }),
  );
  $("place").addEventListener("change", () => {
    remember({ place: Number($("place").value) });
    refreshOverview();
  });
  $("paste").addEventListener("click", paste);
  $("open-folder").addEventListener("click", async () => {
    showError($("download-error"), null);
    try {
      await api.open_place(currentPlace());
    } catch (error) {
      showTab("download");
      showError($("download-error"), error);
    }
  });
  $("form").addEventListener("submit", onDownload);
  // The most recent folder may have changed while the window was in the background.
  window.addEventListener("focus", showPlacePath);

  render();
  $("url").focus();
}

async function updateSettings(changes) {
  settings = await api.save_settings({ ...settings, ...changes });
  if (settings.old_ui !== isOldUi()) {
    useOldUi(settings.old_ui);
    showTab("download");
  }
  render();
}

/** Save a choice made in the main form. Applied right away, stored in the background. */
function remember(changes) {
  Object.assign(settings, changes);
  render();
  api.save_settings(settings).catch((error) => showError($("download-error"), error));
}

const currentKind = () => (audioOnly ? "audio" : settings.kind);
const currentPlace = () => settings.places[settings.place];

function choiceFor(kind) {
  return { kind, format: settings[`${kind}_format`], quality: settings[`${kind}_quality`] };
}

function render() {
  const { kind, format, quality } = choiceFor(currentKind());

  fillSwitch(
    $("kinds"), "kind",
    [{ value: "video", label: "Video" }, { value: "audio", label: "Audio" }]
      .filter(({ value }) => value === "audio" || !audioOnly),
    kind, (value) => pick("kind", value),
  );
  fillSwitch($("formats"), "format", formatOptions(kind), format, (value) => pick("format", value));

  const { note } = catalog.formats[kind][format];
  $("format-note").textContent = note;
  $("format-note").hidden = !note;
  fillQuality($("quality"), kind, format, quality, video?.resolutions);

  fillSelect(
    $("place"),
    settings.places.map((place, index) => ({ value: index, label: place.name })),
    settings.place,
  );
  showPlacePath();
}

function pick(group, value) {
  remember(group === "kind" ? { kind: value } : { [`${currentKind()}_format`]: value });
  // Rendering replaced the radio button, so give the new one keyboard focus.
  document.querySelector(`input[name="${group}"]:checked`)?.focus();
}

async function showPlacePath() {
  const place = currentPlace();
  const line = $("place-path");
  let text;
  let failed = false;
  try {
    text = await api.locate(place);
  } catch (error) {
    text = error.message;
    failed = true;
  }
  // Another place may have been picked while waiting.
  if (place !== currentPlace()) return;
  line.textContent = text;
  line.classList.toggle("error", failed);
}

/** Show a link that came from outside the page, wherever the user is. */
async function takeLink(url) {
  await setMini(false);
  showTab("download");
  openLink(url);
}

async function paste() {
  const text = (await api.clipboard()).trim();
  if (text) openLink(text.replace(/\s+/g, " "));
  $("url").focus();
}

const isSpotify = (url) => /^(https?:\/\/[\w.-]*spotify\.|spotify:)/i.test(url);

function openLink(url) {
  $("url").value = url;
  onLinkChanged();
}

function onLinkChanged() {
  clearTimeout(lookupTimer);
  lookupNumber += 1;
  showError($("url-error"), null);
  showError($("download-error"), null);
  const url = $("url").value.trim();
  audioOnly = isSpotify(url);
  forgetSongs();
  setVideo(null);
  if (/^(https?:\/\/\S+\.\S+|spotify:\w+:\w+)/i.test(url)) {
    const number = lookupNumber;
    lookupTimer = setTimeout(() => lookUp(url, number), LOOKUP_DELAY);
  }
}

async function lookUp(url, number) {
  $("preview").hidden = false;
  $("preview-image").style.visibility = "hidden";
  $("preview-title").textContent = "Loading...";
  $("preview-details").textContent = "";
  try {
    const found = await api.look_up(url);
    if (number !== lookupNumber) return;
    setVideo(found);
    if (found.songs) loadSongs(url);
  } catch (error) {
    if (number !== lookupNumber) return;
    setVideo(null);
    showError($("url-error"), error);
  }
}

function setVideo(found) {
  video = found;
  $("preview").hidden = !video;
  if (video) {
    const length = video.live ? "Live" : formatDuration(video.duration);
    const amount = video.count === null ? length : `${video.count} ${video.unit ?? "videos"}`;
    $("preview-title").textContent = video.title;
    $("preview-details").textContent = [video.channel, amount].filter(Boolean).join(", ");
    $("preview-image").style.visibility = video.thumbnail ? "visible" : "hidden";
    if (video.thumbnail) $("preview-image").src = video.thumbnail;
  }
  const before = video?.last_time && `You already downloaded this (${formatDate(video.last_time)}).`;
  const note = [before, video?.note].filter(Boolean).join(" ");
  $("preview-note").textContent = note;
  $("preview-note").hidden = !note;
  render();
}

async function onDownload(event) {
  event.preventDefault();
  const url = $("url").value.trim();
  showError($("download-error"), null);
  if (!url) {
    $("url").focus();
    return;
  }

  $("download").disabled = true;
  try {
    const choice = { ...choiceFor(currentKind()), quality: Number($("quality").value) };
    await api.download(url, video?.title ?? "", choice, currentPlace(), pickedSongs());
    openLink("");
    watchDownloads();
  } catch (error) {
    showError($("download-error"), error);
  } finally {
    $("download").disabled = false;
  }
}

if (window.pywebview?.api?.start) start();
else window.addEventListener("pywebviewready", start, { once: true });
