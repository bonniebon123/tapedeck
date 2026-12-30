"""The window, and the functions its page can call."""

import logging
import os
import shutil
import subprocess
import sys
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

import webview
from yt_dlp.version import __version__ as ytdlp_version

from tapedeck import __version__, formats, settings, spotify, updates, youtube
from tapedeck.downloads import (
    BASE_OPTIONS,
    Download,
    DownloadQueue,
    YtdlpLog,
    describe_spotify,
    look_up,
    readable_error,
)
from tapedeck.formats import Choice, Extras
from tapedeck.history import History
from tapedeck.matching import Matcher
from tapedeck.places import Place

log = logging.getLogger(__name__)

UI = Path(__file__).parent / "ui"


class Api:
    """Public methods are available to the page as `pywebview.api.<name>`."""

    def __init__(self):
        self._settings = settings.load()
        self._history = History()
        self._matcher = Matcher()
        self._matching = ThreadPoolExecutor(8, thread_name_prefix="matching")
        self._listing: tuple[str, spotify.Listing] | None = None  # the last Spotify link read
        self._queue = DownloadQueue(self._settings.parallel, self._matcher, self._remember)
        self._window = None

    # Settings

    def start(self) -> dict:
        return {
            "settings": self._settings.to_dict(),
            "theme": user_theme(),
            "formats": {
                "video": {key: asdict(f) for key, f in formats.VIDEO.items()},
                "audio": {key: asdict(f) for key, f in formats.AUDIO.items()},
            },
            "resolutions": formats.RESOLUTIONS,
            "bitrates": formats.BITRATES,
            "ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
            "version": __version__,
            "ytdlp": ytdlp_version,
        }

    def save_settings(self, data: dict) -> dict:
        if problem := settings.filename_problem(str(data.get("filename", ""))):
            raise ValueError(problem)
        self._settings = settings.Settings.from_dict(data)
        settings.save(self._settings)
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

    def open_licenses(self) -> None:
        show_in_file_manager(Path(__file__).parent / "licenses", [])

    # Finding things

    def look_up(self, url: str) -> dict:
        url = check_link(url)
        try:
            if spotify.is_spotify(url):
                found = describe_spotify(self._read_spotify(url))
            else:
                found = look_up(url, self._settings.ytdlp_options())
        except Exception as error:
            raise ValueError(readable_error(str(error))) from None
        return found | {"last_time": self._history.last_time(url)}

    def search(self, query: str, kind: str, count: int) -> list[dict]:
        try:
            return youtube.search(query, kind, count, self._request_options())
        except Exception as error:
            raise ValueError(readable_error(str(error))) from None

    def open_link(self, url: str) -> None:
        webbrowser.open(check_link(url))

    # Checking Spotify matches

    def songs(self, url: str) -> list[dict]:
        """The songs behind a Spotify link. Starts matching them in the background."""
        songs = self._read_spotify(check_link(url)).songs
        options = self._request_options()
        for song in songs:
            self._matching.submit(self._matcher.matches, song, options)
        return [{"id": song.id, "name": song.name, "seconds": song.seconds} for song in songs]

    def matches(self, song_ids: list[str]) -> dict[str, list[dict]]:
        """What has been found so far. Songs that are still being looked up are missing."""
        found = self._matcher.found(song_ids)
        return {song_id: [asdict(match) for match in matches] for song_id, matches in found.items()}

    # Downloading

    def download(
        self, url: str, title: str, choice: dict, place: dict, picks: dict | None = None
    ) -> None:
        self._add(check_link(url), title, Choice(**choice), Place.from_dict(place).resolve(), picks)

    def downloads(self) -> list[dict]:
        return self._queue.snapshot()

    def cancel(self, download_id: int) -> None:
        self._queue.cancel(download_id)

    def retry(self, download_id: int) -> None:
        self._queue.retry(download_id)

    def clear_finished(self) -> None:
        self._queue.clear_finished()

    def show(self, download_id: int) -> None:
        download = self._queue.get(download_id)
        show_in_file_manager(download.folder, download.files)

    # History

    def history(self) -> list[dict]:
        return self._history.entries()

    def history_show(self, entry_id: str) -> None:
        entry = self._history.get(entry_id)
        folder = Path(entry["folder"])
        if not folder.is_dir():
            raise ValueError(f"{folder} doesn't exist any more.")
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

    def check_update(self) -> dict:
        latest = updates.latest_version()
        newer = updates.version_key(latest) > updates.version_key(ytdlp_version)
        return {"latest": latest, "newer": newer}

    def install_update(self) -> str:
        return updates.install()

    def restart(self) -> None:
        if any(download["state"] in ("queued", "working") for download in self.downloads()):
            raise ValueError("Wait for your downloads to finish, then restart.")
        updates.restart()
        self._window.destroy()

    # Helpers. Names that start with an underscore can't be called by the page.

    def _request_options(self) -> dict:
        return BASE_OPTIONS | self._settings.ytdlp_options() | {"logger": YtdlpLog()}

    def _read_spotify(self, url: str) -> spotify.Listing:
        if not self._listing or self._listing[0] != url:
            self._listing = (url, spotify.read(url))
        return self._listing[1]

    def _add(self, url: str, title: str, choice: Choice, folder: Path, picks=None) -> None:
        if spotify.is_spotify(url) and choice.kind != "audio":
            raise ValueError("Spotify links can only be saved as audio.")
        self._queue.add(
            url=url,
            title=title or url[:200],
            folder=folder,
            choice=choice,
            filename=self._settings.filename,
            extras=Extras(
                metadata=self._settings.embed_metadata,
                thumbnail=self._settings.embed_thumbnail,
                overrides=self._settings.ytdlp_options(),
            ),
            own_folder=self._settings.list_folders,
            picks=picks or {},
        )

    def _remember(self, download: Download) -> None:
        if self._settings.history:
            self._history.add(
                url=download.url,
                title=download.title,
                choice=asdict(download.choice),
                folder=download.folder,
                files=download.files,
            )

    def _shut_down(self) -> None:
        self._matching.shutdown(wait=False, cancel_futures=True)
        self._queue.shut_down()


def check_link(url: str) -> str:
    url = url.strip()
    if not url.lower().startswith(("http://", "https://", "spotify:")):
        raise ValueError("That doesn't look like a link.")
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
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    api = Api()
    api._window = webview.create_window(
        "Tapedeck",
        str(UI / "index.html"),
        js_api=api,
        width=620,
        height=760,
        min_size=(460, 520),
        text_select=True,
    )
    api._window.events.closing += api._shut_down
    webview.start()
