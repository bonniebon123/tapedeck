import { $, fillSelect, fillSwitch, showError } from "./dom.js";
import { setUpDownloads, watchDownloads } from "./downloads.js";
import { setUpPlaceDialog } from "./places.js";
import { setUpSettings } from "./settings.js";
import { applyTheme } from "./theme.js";

const LOOKUP_DELAY = 400;

const state = {
  settings: null,
  formats: null,
  resolutions: [],
  bitrates: [],
  audioOnly: false, // Spotify links have no video to offer
  video: null, // what the current link points to, once looked up
};

let api;
let lookupTimer;
let lookupNumber = 0;

async function start() {
  api = window.pywebview.api;
  const data = await api.start();
  Object.assign(state, {
    settings: data.settings,
    formats: data.formats,
    resolutions: data.resolutions,
    bitrates: data.bitrates,
  });

  $("user-theme").textContent = data.theme;
  $("ffmpeg-missing").hidden = data.ffmpeg;
  $("versions").textContent = `Tapedeck ${data.version}, yt-dlp ${data.ytdlp}`;

  const settings = { get: () => state.settings, update: updateSettings };
  setUpPlaceDialog(api, settings);
  setUpSettings(api, settings);
  setUpDownloads(api);

  $("url").addEventListener("input", onLinkChanged);
  $("quality").addEventListener("change", () =>
    remember({ [`${currentKind()}_quality`]: Number($("quality").value) }),
  );
  $("place").addEventListener("change", () => remember({ place: Number($("place").value) }));
  $("form").addEventListener("submit", onDownload);
  // The most recent folder may have changed while the window was in the background.
  window.addEventListener("focus", showPlacePath);

  render();
  $("url").focus();
}

async function updateSettings(changes) {
  state.settings = await api.save_settings({ ...state.settings, ...changes });
  render();
}

/** Save a choice made in the main form. Applied right away, stored in the background. */
function remember(changes) {
  Object.assign(state.settings, changes);
  render();
  api.save_settings(state.settings).catch((error) => showError($("download-error"), error));
}

const currentKind = () => (state.audioOnly ? "audio" : state.settings.kind);

function render() {
  const { settings, formats } = state;
  const kind = currentKind();
  const format = settings[`${kind}_format`];

  applyTheme(settings);
  fillSwitch(
    $("kinds"), "kind",
    [{ value: "video", label: "Video" }, { value: "audio", label: "Audio" }]
      .filter(({ value }) => value === "audio" || !state.audioOnly),
    kind, (value) => pick("kind", value),
  );
  fillSwitch(
    $("formats"), "format",
    Object.entries(formats[kind]).map(([value, { label }]) => ({ value, label })),
    format, (value) => pick("format", value),
  );

  const { note, lossless } = formats[kind][format];
  $("format-note").textContent = note;
  $("format-note").hidden = !note;

  renderQuality(kind, lossless);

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

function renderQuality(kind, lossless) {
  const select = $("quality");
  select.disabled = Boolean(lossless);
  if (lossless) {
    fillSelect(select, [{ value: 0, label: "Full quality" }], 0);
    return;
  }

  const wanted = state.settings[`${kind}_quality`];
  if (kind === "audio") {
    const bitrates = state.bitrates.map((rate) => ({ value: rate, label: `Up to ${rate} kbps` }));
    fillSelect(select, [{ value: 0, label: "Best available" }, ...bitrates], wanted);
    return;
  }

  const known = state.video?.resolutions ?? [];
  const sizes = known.length ? known : state.resolutions;
  const best = known.length ? `Best available (${sizeLabel(known[0])})` : "Best available";
  // If this video doesn't come in the usual size, show the closest one below it.
  const closest = sizes.find((size) => size <= wanted) ?? sizes.at(-1);
  fillSelect(
    select,
    [{ value: 0, label: best }, ...sizes.map((size) => ({ value: size, label: sizeLabel(size) }))],
    wanted === 0 ? 0 : closest,
  );
}

function sizeLabel(size) {
  const name = { 4320: "8K", 2160: "4K" }[size];
  return name ? `${size}p ${name}` : `${size}p`;
}

async function showPlacePath() {
  const place = state.settings.places[state.settings.place];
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
  if (place !== state.settings.places[state.settings.place]) return;
  line.textContent = text;
  line.classList.toggle("error", failed);
}

function onLinkChanged() {
  clearTimeout(lookupTimer);
  lookupNumber += 1;
  showError($("url-error"), null);
  showError($("download-error"), null);
  const url = $("url").value.trim();
  state.audioOnly = /^https?:\/\/[\w.]*spotify\.(com|link)\//i.test(url);
  setVideo(null);
  if (/^https?:\/\/\S+\.\S+/i.test(url)) {
    lookupTimer = setTimeout(() => lookUp(url, lookupNumber), LOOKUP_DELAY);
  }
}

async function lookUp(url, number) {
  $("preview").hidden = false;
  $("preview-image").style.visibility = "hidden";
  $("preview-title").textContent = "Looking up the link…";
  $("preview-details").textContent = "";
  try {
    const video = await api.look_up(url);
    if (number === lookupNumber) setVideo(video);
  } catch (error) {
    if (number !== lookupNumber) return;
    setVideo(null);
    showError($("url-error"), error);
  }
}

function setVideo(video) {
  state.video = video;
  $("preview").hidden = !video;
  if (video) {
    const length = video.live ? "Live now" : formatDuration(video.duration);
    const amount = video.count === null ? length : `${video.count} ${video.unit ?? "videos"}`;
    $("preview-title").textContent = video.title;
    $("preview-details").textContent = [video.channel, amount].filter(Boolean).join(" · ");
    $("preview-image").style.visibility = video.thumbnail ? "visible" : "hidden";
    if (video.thumbnail) $("preview-image").src = video.thumbnail;
  }
  $("preview-note").textContent = video?.note ?? "";
  $("preview-note").hidden = !video?.note;
  render();
}

function formatDuration(seconds) {
  if (!seconds) return "";
  const [h, m, s] = [seconds / 3600, (seconds / 60) % 60, seconds % 60].map(Math.floor);
  const pad = (number) => String(number).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

async function onDownload(event) {
  event.preventDefault();
  const { settings, video } = state;
  const kind = currentKind();
  const url = $("url").value.trim();
  showError($("download-error"), null);
  if (!url) {
    $("url").focus();
    return;
  }

  $("download").disabled = true;
  try {
    const choice = {
      kind,
      format: settings[`${kind}_format`],
      quality: Number($("quality").value),
    };
    await api.download(url, video?.title ?? "", choice, settings.places[settings.place]);
    $("url").value = "";
    onLinkChanged();
    watchDownloads();
  } catch (error) {
    showError($("download-error"), error);
  } finally {
    $("download").disabled = false;
  }
}

if (window.pywebview?.api?.start) start();
else window.addEventListener("pywebviewready", start, { once: true });
