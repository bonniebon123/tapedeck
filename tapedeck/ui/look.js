import { $, element } from "./dom.js";
import { contrast, fromHsl, isLight, toHsl } from "./theme.js";

const root = document.documentElement;

export let fields; // the limits and defaults of everything that can be changed
export let look; // what's in use now

const words = new Map(); // key -> { nodes, standard }
const prefersLight = matchMedia("(prefers-color-scheme: light)");
let shown; // the look on the screen, which is another one while the old interface is on
let oldUi = false;
let ownFrame = false;
let api;
let shownImage = null;
let windowVisible = true;
let windowActive = true;

export function setUpLook(bridge, data) {
  api = bridge;
  fields = data.look_fields;
  ownFrame = data.own_frame;
  oldUi = data.settings.old_ui;
  windowActive = data.active;
  for (const node of document.querySelectorAll("[data-text], [data-text-placeholder]")) {
    const key = node.dataset.text ?? node.dataset.textPlaceholder;
    const standard = node.dataset.text ? node.textContent.trim() : node.placeholder;
    if (!words.has(key)) words.set(key, { nodes: [], standard });
    words.get(key).nodes.push(node);
  }
  applyLook(data.look);
  prefersLight.addEventListener("change", () => oldUi && applyLook(look));
  if (!ownFrame) { // on Windows the app itself says so, see window.js
    window.addEventListener("focus", () => setWindowActive(true));
    window.addEventListener("blur", () => setWindowActive(false));
  }
}

export function setWindowActive(active) {
  windowActive = active;
  if (shown?.image) showBackground();
}

export const isOldUi = () => oldUi;

export function useOldUi(on) {
  if (on === oldUi) return;
  oldUi = on;
  applyLook(look);
}

export const wordings = () => [...words].map(([key, { standard }]) => ({ key, standard }));
export const wordingOf = (key) => look.texts[key] ?? words.get(key).standard;
export const standardWording = (key) => words.get(key).standard;

/** Show a look, or the old interface instead of it. */
export function applyLook(next) {
  look = next;
  shown = oldUi ? fields.old_ui[prefersLight.matches ? "light" : "dark"] : look;
  root.toggleAttribute("data-old", oldUi);
  document.body.classList.toggle("own-frame", ownFrame && !oldUi);
  const px = (name) => `${shown[name]}px`;
  const dark = !isLight(shown.panel_opacity > 40 ? shown.panel : shown.background);
  const font = (name) => `"${shown[name]}", "Segoe UI", system-ui, sans-serif`;
  $("look-style").textContent = `:root {
    color-scheme: ${dark ? "dark" : "light"};
    --accent: ${shown.accent};
    --on-accent: ${isLight(shown.accent) ? "#16151c" : "#ffffff"};
    --background: ${shown.background};
    --background-end: ${shown.background_end};
    --background-angle: ${shown.background_angle}deg;
    --surface: ${shown.control};
    --text: ${shown.text};
    --muted: ${shown.muted};
    --line: color-mix(in srgb, var(--text) 13%, transparent);
    --error: ${dark ? "#ff8f88" : "#b3261e"};
    --warning: ${dark ? "#ffc861" : "#8a5a00"};
    --panel: ${shown.panel};
    --panel-opacity: ${shown.panel_opacity}%;
    --panel-blur: ${px("panel_blur")};
    --panel-border: ${shown.panel_border};
    --panel-border-width: ${px("panel_border_width")};
    --panel-corner: ${px("panel_corner")};
    --panel-shadow: 0 6px 22px rgb(0 0 0 / ${shown.panel_shadow}%);
    --panel-glow: 0 0 ${px("panel_glow")} color-mix(in srgb, var(--accent) ${shown.panel_glow ? 55 : 0}%, transparent);
    --corner: ${px("control_corner")};
    --control: ${px("control_height")};
    --window-border: ${shown.window_border};
    --window-border-width: ${px("window_border_width")};
    --window-corner: ${px("window_corner")};
    --font: ${font("font")};
    --heading-font: ${font("heading_font")};
    --heading-size: ${px("heading_size")};
    --heading-weight: ${shown.heading_weight};
    --text-size: ${px("text_size")};
    --gap: ${px("gap")};
    --image-dim: ${shown.image_dim}%;
  }`;
  root.dataset.tabs = shown.tabs_place;
  root.dataset.tabsStyle = shown.tabs_style;
  root.toggleAttribute("data-caps", shown.caps);
  root.toggleAttribute("data-still", !shown.animations);
  // Frosted glass over a plain colour looks the same as without, but keeps the graphics card busy.
  root.toggleAttribute("data-picture", Boolean(shown.image));
  root.toggleAttribute("data-frosted", Boolean(shown.image && shown.panel_blur && shown.panel_opacity < 100));
  applyWording();
  applyLayout();
  showBackground();
}

function applyWording() {
  for (const [key, { nodes, standard }] of words) {
    const text = shown.texts[key] ?? standard;
    for (const node of nodes) {
      if (node.dataset.text === undefined) {
        node.placeholder = text;
        continue;
      }
      if (node.textContent !== text) node.textContent = text;
      // Buttons that only show their icon still need a name.
      const button = node.closest("button[data-item]");
      if (button) button.title = button.ariaLabel = text;
    }
  }
}

export const zones = () => [...document.querySelectorAll("[data-zone]")];
export const itemNode = (item) => document.querySelector(`[data-item="${item}"]`);

function applyLayout() {
  for (const zone of zones()) {
    const wanted = shown.layout[zone.dataset.zone];
    const current = [...zone.children].map((child) => child.dataset.item);
    if (wanted.join() !== current.join()) zone.append(...wanted.map(itemNode));
  }
  for (const node of document.querySelectorAll("[data-item]")) {
    node.classList.toggle("is-hidden", shown.hidden.includes(node.dataset.item));
  }
}

/** The layout as it is on the page, after things have been dragged. */
export function readLayout() {
  return Object.fromEntries(
    zones().map((zone) => [zone.dataset.zone, [...zone.children].map((child) => child.dataset.item).filter(Boolean)]),
  );
}

// The background

export const isVideo = (name) => fields.videos.includes(name.split(".").at(-1));

async function showBackground() {
  const holder = $("backdrop-media");
  const { image, image_fit: fit } = shown;
  const motion = isMoving();
  // A video can be paused, but a GIF has to be swapped for a still picture.
  const showing = [image, fit === "tile", motion || !image.endsWith(".gif")].join();
  if (showing !== shownImage) {
    shownImage = showing;
    const link = image && (await api.background_link(image));
    if (shownImage !== showing) return;
    holder.replaceChildren();
    if (link) holder.append(await makeBackground(link));
  }
  const media = holder.firstElementChild;
  if (!media) return;
  const spot = `${shown.image_x}% ${shown.image_y}%`;
  Object.assign(media.style, {
    // A blurred picture fades out at its edges, so push those out of sight.
    inset: `${-2 * shown.image_blur}px`,
    filter: shown.image_blur ? `blur(${shown.image_blur}px)` : "",
    objectFit: fit === "contain" ? "contain" : "cover",
    objectPosition: spot,
  });
  if (media.tagName === "DIV") {
    media.style.backgroundSize = `${2.4 * shown.image_zoom}px auto`;
    media.style.backgroundPosition = spot;
  } else {
    media.style.transformOrigin = spot;
    media.style.transform = shown.image_zoom === 100 ? "" : `scale(${shown.image_zoom / 100})`;
  }
  playBackground();
}

async function makeBackground(link) {
  const { image, image_fit: fit } = shown;
  if (isVideo(image)) {
    return element("video", { src: link, muted: true, loop: true, playsInline: true, crossOrigin: "anonymous" });
  }
  const still = !isMoving() && image.endsWith(".gif") ? await firstFrame(link) : link;
  if (fit !== "tile") return element("img", { src: still, alt: "" });
  const tiles = element("div");
  tiles.style.backgroundImage = `url("${still}")`;
  return tiles;
}

async function firstFrame(link) {
  const picture = element("img", { crossOrigin: "anonymous", src: link });
  await picture.decode();
  const canvas = element("canvas", { width: picture.naturalWidth, height: picture.naturalHeight });
  canvas.getContext("2d").drawImage(picture, 0, 0);
  return canvas.toDataURL();
}

export function setWindowVisible(visible) {
  windowVisible = visible;
  showBackground();
}

export const isWindowVisible = () => windowVisible;

/** Backgrounds only move while someone is likely to be looking. */
function isMoving() {
  return shown.motion && windowVisible && (shown.motion_always || windowActive);
}

function playBackground() {
  const video = $("backdrop-media").querySelector("video");
  if (!video) return;
  if (isMoving()) video.play().catch(() => {});
  else video.pause();
}

/** Colours that go with the background: the strongest hue in it, and dark shades of it. */
export async function coloursFromBackground() {
  const link = look.image && (await api.background_link(look.image));
  if (!link) throw new Error("Pick a background first");
  let source;
  if (isVideo(look.image)) {
    source = element("video", { crossOrigin: "anonymous", muted: true, src: link });
    await new Promise((resolve, reject) => {
      source.onseeked = resolve;
      source.onerror = () => reject(new Error("Can't read that video"));
      source.onloadeddata = () => { source.currentTime = Math.min(1, source.duration / 2); };
    });
  } else {
    source = element("img", { crossOrigin: "anonymous", src: link });
    await source.decode();
  }
  const size = 64;
  const canvas = element("canvas", { width: size, height: size });
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.drawImage(source, 0, 0, size, size);
  const { data } = pen.getImageData(0, 0, size, size);

  const hues = Array.from({ length: 24 }, () => ({ weight: 0, saturation: 0 }));
  let total = 0;
  for (let i = 0; i < data.length; i += 4) {
    const [hue, saturation, lightness] = toHsl(data.subarray(i, i + 3));
    // Near black or white, a colour has a hue on paper that nobody can see.
    const weight = saturation * (1 - Math.abs(2 * lightness - 1));
    const bucket = hues[Math.floor(hue / 15) % 24];
    bucket.weight += weight;
    bucket.saturation += saturation * weight;
    total += weight;
  }
  const best = hues.reduce((a, b) => (b.weight > a.weight ? b : a));
  const hue = hues.indexOf(best) * 15 + 7;
  const colourful = total / (size * size) > 0.02;
  const strength = colourful ? Math.min(0.95, Math.max(0.5, best.saturation / best.weight)) : 0;
  const shade = (saturation, lightness) => fromHsl(hue, strength * saturation, lightness);
  return {
    accent: shade(1, 0.7),
    text: shade(0.3, 0.96),
    muted: shade(0.25, 0.72),
    background: shade(0.4, 0.1),
    background_end: shade(0.5, 0.2),
    panel: shade(0.35, 0.14),
    panel_border: shade(0.4, 0.32),
    control: shade(0.35, 0.1),
    window_border: shade(0.6, 0.48),
  };
}

/** What makes the current colours hard to read, if anything. */
export function readingProblem() {
  const behind = look.panel_opacity > 40 ? look.panel : look.background;
  if (contrast(look.text, behind) < 4) return "Text is hard to read on this color";
  if (contrast(look.muted, behind) < 2.6) return "Gray text is hard to read on this color";
  if (contrast(look.text, look.control) < 4) return "Text is hard to read on buttons";
  return "";
}
