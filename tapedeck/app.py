"""The window, and the functions its page can call."""

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

import webview

from tapedeck import __version__, formats, settings, updates
from tapedeck.calls import LookCalls, PlayerCalls, WindowCalls, make_picture
from tapedeck.desktop import SIZE, SMALLEST, WINDOWS, Desktop, only_copy
from tapedeck.formats import Choice
from tapedeck.history import History
from tapedeck.looks import READY_MADE, Looks, describe_fields
from tapedeck.media import MediaServer
from tapedeck.places import Place

if TYPE_CHECKING:
    from tapedeck.downloads import Download, DownloadQueue
    from tapedeck.engine import Engine

log = logging.getLogger(__name__)

UI = Path(__file__).parent / "ui"
ICON = Path(__file__).parent / "icon.ico"

# Parts of a browser that a page from the app's own folder has no use for
BROWSER_OPTIONS = (
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-extensions",
    "--disable-sync",
    "--renderer-process-limit=1",
)


class Api(LookCalls, WindowCalls, PlayerCalls):
    """Public methods are available to the page as `pywebview.api.<name>`."""

    def __init__(self):
        self._settings = settings.load()
        self._history = History()
        self._engine_lock = threading.Lock()
        self._loaded_engine: Engine | None = None
        self._tracking = False
        self._looks = Looks(older_look)
        self._media = MediaServer()
        self._desktop = Desktop()
        self._window = None
        self._asked_to_close = False

    # Settings

    def start(self) -> dict:
        return {
            "settings": self._settings.to_dict(),
            "look": self._looks.current,
            "saved_looks": self._looks.saved,
            "look_fields": describe_fields(),
            "pinned": self._desktop.pinned,
            "own_frame": WINDOWS,
            "active": self._desktop.active,
            "theme": user_theme(),
            "formats": {
                "video": {key: asdict(f) for key, f in formats.VIDEO.items()},
                "audio": {key: asdict(f) for key, f in formats.AUDIO.items()},
            },
            "resolutions": formats.RESOLUTIONS,
            "bitrates": formats.BITRATES,
            "ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
            "version": __version__,
            "ytdlp": updates.current_version(),
        }

    def save_settings(self, data: dict) -> dict:
        filename = str(data.get("filename", ""))
        if filename != self._settings.filename and (
            problem := settings.filename_problem(filename) or settings.template_problem(filename)
        ):
            raise ValueError(problem)
        self._settings = settings.Settings.from_dict(data)
        settings.save(self._settings)
        self._apply_settings()
        return self._settings.to_dict()

    def locate(self, place: dict) -> str:
        """The folder a place points at right now."""
        return str(Place.from_dict(place).resolve())

    def choose_folder(self) -> str | None:
        picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return picked[0] if picked else None

    def open_config(self) -> None:
        user_theme()
        show_in_file_manager(settings.config_dir(), [])

    def open_place(self, place: dict) -> None:
        show_in_file_manager(Place.from_dict(place).resolve(), [])

    def open_licenses(self) -> None:
        show_in_file_manager(Path(__file__).parent / "licenses", [])

    # Finding things

    def look_up(self, url: str) -> dict:
        url = check_link(url)
        found = self._engine.look_up(url, self._settings)
        return found | {"last_time": self._history.last_time(url)}

    def search(self, query: str, kind: str, count: int) -> list[dict]:
        return self._engine.search(query, kind, count, self._settings)

    def open_link(self, url: str) -> None:
        webbrowser.open(check_link(url))

    # Checking Spotify matches

    def songs(self, url: str) -> list[dict]:
        """The songs behind a Spotify link. Starts matching them in the background."""
        return self._engine.songs(check_link(url), self._settings)

    def matches(self, song_ids: list[str]) -> dict[str, list[dict]]:
        """What has been found so far. Songs that are still being looked up are missing."""
        return self._engine.matches(song_ids)

    # Downloading

    def download(
        self, url: str, title: str, choice: dict, place: dict, picks: dict | None = None
    ) -> None:
        self._add(check_link(url), title, Choice(**choice), Place.from_dict(place).resolve(), picks)

    def downloads(self) -> list[dict]:
        if not self._loaded_engine:
            return []
        downloads = self._queue.snapshot()
        if any(is_active(download) for download in downloads):
            self._track_progress()
        return downloads

    def cancel(self, download_id: int) -> None:
        self._queue.cancel(download_id)

    def retry(self, download_id: int) -> None:
        self._queue.retry(download_id)

    def clear_finished(self) -> None:
        if self._loaded_engine:
            self._queue.clear_finished()

    def show(self, download_id: int) -> None:
        download = self._queue.get(download_id)
        show_in_file_manager(download.folder, download.files)

    # History

    def history(self) -> list[dict]:
        return [self._with_picture(entry) for entry in self._history.entries()]

    def history_show(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        folder = Path(entry["folder"])
        if not folder.is_dir():
            raise ValueError(f"{folder} doesn't exist anymore")
        show_in_file_manager(folder, [Path(file) for file in entry["files"]])

    def history_again(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        choice = Choice(entry["kind"], entry["format"], entry["quality"])
        folder = Place("", entry["folder"]).resolve()
        self._add(check_link(entry["url"]), entry["title"], choice, folder)

    def history_remove(self, entry_id: str) -> None:
        self._history.remove(entry_id)

    def history_clear(self) -> None:
        self._history.clear()

    # Updating yt-dlp

    def check_update(self, starting: bool = False) -> dict:
        """Whether there's a newer yt-dlp. Starting the app looks only once a day."""
        latest = updates.latest_version(at_most_daily=starting)
        newer = updates.version_key(latest) > updates.version_key(updates.current_version())
        return {"latest": latest, "newer": newer}

    def install_update(self) -> str:
        return updates.install()

    def restart(self) -> None:
        if any(is_active(download) for download in self.downloads()):
            raise ValueError("Wait for your downloads to finish first")
        updates.restart()
        self._desktop.quit()

    def keep_open(self) -> None:
        """The user decided not to close after all."""
        self._asked_to_close = False
        self._desktop.stay()

    # Helpers. Names that start with an underscore can't be called by the page.

    @property
    def _engine(self) -> "Engine":
        """Loaded when it's first needed, together with the newest yt-dlp there is."""
        with self._engine_lock:
            if not self._loaded_engine:
                updates.activate()
                from tapedeck.engine import Engine

                self._loaded_engine = Engine(
                    self._settings.parallel, self._remember, self._tell_finished
                )
            return self._loaded_engine

    @property
    def _queue(self) -> "DownloadQueue":
        return self._engine.queue

    def _add(self, url: str, title: str, choice: Choice, folder: Path, picks=None) -> None:
        self._engine.download(url, title, choice, folder, self._settings, picks)
        self._track_progress()

    def _track_progress(self) -> None:
        """Keep the taskbar button up to date, also while the page is asleep."""
        if self._tracking or not WINDOWS:
            return
        self._tracking = True

        def track():
            while active := [d["percent"] for d in self._queue.snapshot() if is_active(d)]:
                self._desktop.progress(sum(active) / len(active))
                time.sleep(1)
            self._tracking = False
            self._desktop.progress(None)

        threading.Thread(target=track, daemon=True, name="progress").start()

    def _remember(self, download: "Download") -> None:
        if self._settings.history:
            entry_id = self._history.add(
                url=download.url,
                title=download.title,
                choice=asdict(download.choice),
                folder=download.folder,
                files=download.files,
            )
            make_picture(download.files[0], self._history.picture(entry_id))

    def _tell_finished(self, download: "Download") -> None:
        if self._settings.notify:
            done = download.state == "done"
            self._desktop.notify("Download finished" if done else "Download failed", download.title)

    def _offer_link(self, url: str) -> None:
        self._desktop.tell_page("link", url=url)
        self._desktop.notify("Link copied", f"Click to download {url}")

    def _apply_settings(self) -> None:
        self._desktop.tray_on_close = self._settings.tray_on_close
        self._desktop.set_frame(own=not self._settings.old_ui)
        self._desktop.watch_clipboard(self._settings.clipboard, self._offer_link)

    def _closing(self) -> bool:
        """Returns False to keep the window open."""
        busy = any(is_active(download) for download in self.downloads())
        if busy and not self._desktop.stays_open and not self._asked_to_close:
            self._asked_to_close = True  # so that closing twice always works
            self._desktop.bring_back()
            self._desktop.tell_page("closing")
            return False
        if self._desktop.closing():
            return False
        self._shut_down()
        return True

    def _shut_down(self) -> None:
        self._media.shut_down()
        if self._loaded_engine:
            self._loaded_engine.shut_down()


def is_active(download: dict) -> bool:
    return download["state"] in ("queued", "working")


def older_look() -> dict:
    """The colours picked in a version from before looks existed."""
    try:
        old = json.loads((settings.config_dir() / "settings.json").read_text("utf-8-sig"))
        look = READY_MADE["Light"] if old.get("appearance") == "light" else {}
        return look | ({"accent": old["accent"]} if old.get("accent") else {})
    except (OSError, ValueError, AttributeError):
        return {}


def check_link(url: str) -> str:
    url = url.strip()
    if not url.lower().startswith(("http://", "https://", "spotify:")):
        raise ValueError("That's not a link")
    return url


def user_theme() -> str:
    """The user's theme.css, created from the bundled template the first time."""
    path = settings.config_dir() / "theme.css"
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(UI / "theme-template.css", path)
        return path.read_text("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        log.exception("Could not read %s", path)
        return ""


def show_in_file_manager(folder: Path, files: list[Path]) -> None:
    single = files[0] if len(files) == 1 and files[0].exists() else None
    if sys.platform == "win32":
        if single:
            subprocess.Popen(f'explorer /select,"{single}"')
        else:
            os.startfile(folder)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", single] if single else ["open", folder])
    else:
        subprocess.Popen(["xdg-open", folder])


def use_bundled_tools() -> None:
    """In the built app, let yt-dlp find the ffmpeg and Deno that were packed with it."""
    if bundle := getattr(sys, "_MEIPASS", None):
        os.environ["PATH"] = bundle + os.pathsep + os.environ.get("PATH", "")


def main() -> None:
    use_bundled_tools()
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = " ".join(
        [os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", ""), *BROWSER_OPTIONS]
    ).strip()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    api = Api()
    if not only_copy(api._desktop.bring_back):
        return
    api._window = webview.create_window(
        "Tapedeck",
        str(UI / "index.html"),
        js_api=api,
        width=SIZE[0],
        height=SIZE[1],
        min_size=SMALLEST,
        frameless=WINDOWS and not api._settings.old_ui,  # the page draws its own title bar
        easy_drag=False,
        shadow=False,
        draggable=True,
        text_select=True,
        background_color=api._looks.current["background"],
    )
    api._desktop.attach(api._window, ICON)
    api._apply_settings()
    api._window.events.loaded += api._show_look
    api._window.events.closing += api._closing
    webview.start()
    api._shut_down()
