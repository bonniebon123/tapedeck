import { fillSelect } from "./dom.js";

/** What the formats, resolutions and bitrates are. Filled in once at the start. */
export const catalog = { formats: null, resolutions: [], bitrates: [] };

export function formatOptions(kind) {
  return Object.entries(catalog.formats[kind]).map(([value, { label }]) => ({ value, label }));
}

/** Fill a quality menu. `known` lists the sizes a particular video really has. */
export function fillQuality(select, kind, format, wanted, known = []) {
  const { lossless } = catalog.formats[kind][format];
  select.disabled = Boolean(lossless);
  if (lossless) {
    fillSelect(select, [{ value: 0, label: "Full quality" }], 0);
    return;
  }

  if (kind === "audio") {
    const bitrates = catalog.bitrates.map((rate) => ({ value: rate, label: `Up to ${rate} kbps` }));
    fillSelect(select, [{ value: 0, label: "Best available" }, ...bitrates], wanted);
    return;
  }

  const sizes = known.length ? known : catalog.resolutions;
  const best = known.length ? `Best available (${sizeLabel(known[0])})` : "Best available";
  // If this video doesn't come in the usual size, show the closest one below it.
  const closest = sizes.find((size) => size <= wanted) ?? sizes.at(-1);
  fillSelect(
    select,
    [{ value: 0, label: best }, ...sizes.map((size) => ({ value: size, label: sizeLabel(size) }))],
    wanted === 0 ? 0 : closest,
  );
}

/** For example "MP4, up to 1080p". */
export function describeChoice({ kind, format, quality }) {
  const { label, lossless } = catalog.formats[kind][format];
  if (lossless) return label;
  if (!quality) return `${label}, best quality`;
  return `${label}, up to ${kind === "video" ? sizeLabel(quality) : `${quality} kbps`}`;
}

function sizeLabel(size) {
  const name = { 4320: "8K", 2160: "4K" }[size];
  return name ? `${size}p ${name}` : `${size}p`;
}

export function formatDuration(seconds) {
  if (!seconds) return "";
  const [h, m, s] = [seconds / 3600, (seconds / 60) % 60, seconds % 60].map(Math.floor);
  const pad = (number) => String(number).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

export function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
