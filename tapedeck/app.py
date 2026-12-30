"""The window, and the functions its page can call."""

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import webview
from yt_dlp.version import __version__ as ytdlp_version

from tapedeck import __version__, formats, settings, spotify
from tapedeck.downloads import DownloadQueue, look_up, readable_error
from tapedeck.formats import Choice, Extras
from tapedeck.places import Place

UI = Path(__file__).parent / "ui"


class Api:
    """Public methods are available to the page as `pywebview.api.<name>`."""

    def __init__(self):
        self._settings = settings.load()
        self._queue = DownloadQueue(self._settings.parallel)
        self._window = None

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

    def look_up(self, url: str) -> dict:
        try:
            return look_up(check_url(url), self._settings.ytdlp_options())
        except Exception as error:
            raise ValueError(readable_error(str(error))) from None

    def locate(self, place: dict) -> str:
        """The folder a place points at right now."""
        return str(Place.from_dict(place).resolve())

    def choose_folder(self) -> str | None:
        picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return picked[0] if picked else None

    def download(self, url: str, title: str, choice: dict, place: dict) -> None:
        url = check_url(url)
        if spotify.is_spotify(url) and choice.get("kind") != "audio":
            raise ValueError("Spotify links can only be saved as audio.")
        self._queue.add(
            url=url,
            title=title or url,
            folder=Place.from_dict(place).resolve(),
            choice=Choice(**choice),
            filename=self._settings.filename,
            extras=Extras(
                metadata=self._settings.embed_metadata,
                thumbnail=self._settings.embed_thumbnail,
                overrides=self._settings.ytdlp_options(),
            ),
        )

    def downloads(self) -> list[dict]:
        return self._queue.snapshot()

    def cancel(self, download_id: int) -> None:
        self._queue.cancel(download_id)

    def clear_finished(self) -> None:
        self._queue.clear_finished()

    def show(self, download_id: int) -> None:
        download = self._queue.get(download_id)
        show_in_file_manager(download.folder, download.files)

    def open_config(self) -> None:
        user_theme()
        show_in_file_manager(settings.config_dir(), [])


def check_url(url: str) -> str:
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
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
        logging.exception("Could not read %s", path)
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
    """In the built app, let yt-dlp find the Deno that was packed with it."""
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
        width=580,
        height=720,
        min_size=(440, 520),
        text_select=True,
    )
    api._window.events.closing += api._queue.shut_down
    webview.start()
