import { $ } from "./dom.js";

let api;

export function setUpUpdates(app) {
  api = app.api;
  $("check-update").addEventListener("click", check);
  $("update-now").addEventListener("click", install);
  if (app.settings.check_updates) {
    api.check_update()
      .then(({ latest, newer }) => newer && offer(latest))
      .catch(() => {}); // being offline isn't worth a message at every start
  }
}

async function check() {
  const button = $("check-update");
  if (button.dataset.next) return install();

  button.disabled = true;
  say("Checking…");
  try {
    const { latest, newer } = await api.check_update();
    if (newer) offer(latest);
    else say("You have the latest version.");
  } catch (error) {
    say(error.message);
  }
  button.disabled = false;
}

function offer(version) {
  next("install", `yt-dlp ${version} is available.`, "Update");
}

async function install() {
  const button = $("check-update");
  if (button.dataset.next === "restart") {
    try {
      await api.restart();
    } catch (error) {
      say(error.message);
    }
    return;
  }
  button.disabled = $("update-now").disabled = true;
  say("Updating…");
  try {
    const version = await api.install_update();
    next("restart", `yt-dlp ${version} is ready.`, "Restart Tapedeck");
  } catch (error) {
    say(error.message);
  }
  button.disabled = $("update-now").disabled = false;
}

/** The same step is offered on the Download tab and in Settings. */
function next(step, text, label) {
  $("check-update").dataset.next = step;
  $("check-update").textContent = $("update-now").textContent = label;
  $("update-notice").hidden = false;
  say(text);
}

function say(text) {
  $("update-status").textContent = $("update-text").textContent = text;
}
