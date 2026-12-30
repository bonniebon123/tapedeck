import { $, showError } from "./dom.js";

let app;
let files = [];
let from = null; // what the files belong to
let position = 0;
let volumeTimer;

export function setUpPlayer(application) {
  app = application;
  const media = $("player-media");
  $("player-close").addEventListener("click", () => $("player").close());
  $("player").addEventListener("close", () => {
    media.removeAttribute("src");
    media.load(); // lets go of the file, so it can be moved or deleted
  });
  $("player-back").addEventListener("click", () => show(position - 1));
  $("player-forward").addEventListener("click", () => show(position + 1));
  $("player-open").addEventListener("click", async () => {
    try {
      media.pause();
      await app.api.open_file(from.source, from.id, position);
    } catch (error) {
      showError($("player-error"), error);
    }
  });
  media.addEventListener("ended", () => { if (position < files.length - 1) show(position + 1); });
  media.addEventListener("error", () => {
    if (!media.getAttribute("src")) return;
    showError($("player-error"), "Can't play this file here, try your default player");
  });
  media.addEventListener("volumechange", () => {
    clearTimeout(volumeTimer);
    volumeTimer = setTimeout(() => app.update({ volume: Math.round(media.volume * 100) }), 500);
  });
}

/** Play the files of a download or a history entry. */
export async function play(source, id, picture = null) {
  files = await app.api.play(source, id);
  from = { source, id };
  $("player-media").poster = picture ?? "";
  $("player-media").volume = app.settings.volume / 100;
  $("player-steps").hidden = files.length < 2;
  $("player").showModal();
  show(0);
}

function show(number) {
  position = number;
  const file = files[position];
  showError($("player-error"), null);
  $("player-title").textContent = file.name;
  $("player-position").textContent = `${position + 1} of ${files.length}`;
  $("player-back").disabled = position === 0;
  $("player-forward").disabled = position === files.length - 1;
  $("player-media").dataset.kind = file.kind;
  $("player-media").src = file.link;
  $("player-media").play().catch(() => {}); // the error event says what went wrong
}
