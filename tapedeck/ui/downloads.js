import { $, element } from "./dom.js";

const REFRESH_EVERY = 400;

const rows = new Map(); // download id -> <li>
let api;
let timer = null;

export function setUpDownloads(bridge) {
  api = bridge;
  $("clear-finished").addEventListener("click", async () => {
    await api.clear_finished();
    watchDownloads();
  });
}

/** Refresh the list now, and keep going for as long as something is running. */
export async function watchDownloads() {
  clearTimeout(timer);
  const downloads = await api.downloads();
  render(downloads);
  clearTimeout(timer);
  if (downloads.some(isActive)) timer = setTimeout(watchDownloads, REFRESH_EVERY);
}

const isActive = ({ state }) => state === "queued" || state === "working";

function render(downloads) {
  const running = downloads.filter(isActive).length;
  $("tab-download").textContent = running ? `Download (${running})` : "Download";
  $("downloads").hidden = downloads.length === 0;
  $("clear-finished").disabled = downloads.every(isActive);

  const current = new Set(downloads.map(({ id }) => id));
  for (const [id, row] of rows) {
    if (current.has(id)) continue;
    row.remove();
    rows.delete(id);
  }
  // Newest first, so new rows always go on top.
  for (const download of downloads.toReversed()) {
    if (!rows.has(download.id)) {
      const row = $("download-item").content.cloneNode(true).firstElementChild;
      rows.set(download.id, row);
      $("download-list").prepend(row);
    }
    renderRow(rows.get(download.id), download);
  }
}

function renderRow(row, download) {
  const active = isActive(download);
  row.dataset.state = download.state;
  row.querySelector(".item-title").textContent = download.title;
  row.querySelector("progress").hidden = !active;
  row.querySelector("progress").value = download.percent;
  row.querySelector(".item-status").textContent = describe(download);

  const button = row.querySelector(".item-action");
  button.hidden = !active && !download.saved;
  button.textContent = active ? "Cancel" : "Show";
  button.ariaLabel = `${button.textContent} ${download.title}`;
  button.onclick = async () => {
    if (!active) return api.show(download.id);
    await api.cancel(download.id);
    return watchDownloads();
  };

  const retry = row.querySelector(".item-retry");
  retry.hidden = active || (download.state === "done" && !download.missed.length);
  retry.ariaLabel = `Retry ${download.title}`;
  retry.onclick = async () => {
    await api.retry(download.id);
    return watchDownloads();
  };

  const missed = row.querySelector(".item-missed");
  missed.hidden = !download.missed.length;
  if (!missed.hidden && missed.dataset.names !== download.missed.join("\n")) {
    missed.dataset.names = download.missed.join("\n");
    missed.querySelector("summary").textContent = `${download.missed.length} not saved`;
    missed.querySelector("ul").replaceChildren(
      ...download.missed.map((name) => element("li", { textContent: name })),
    );
  }
}

function describe({ state, stage, percent, speed, eta, format, folder }) {
  if (state === "done") return `${stage} · ${folder}`;
  if (state !== "working") return stage;
  return [
    stage,
    stage.startsWith("Downloading") && `${Math.floor(percent)}%`,
    format.toUpperCase(),
    speed && `${(speed / 1e6).toFixed(1)} MB/s`,
    eta && `${formatEta(eta)} left`,
  ].filter(Boolean).join(" · ");
}

function formatEta(seconds) {
  if (seconds < 60) return `${Math.ceil(seconds)} s`;
  if (seconds < 3600) return `${Math.ceil(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1)} h`;
}
