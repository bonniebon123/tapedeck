"""The parts of the page's API that aren't about downloading: looks, the window and the player."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import webview

from tapedeck.desktop import Desktop
from tapedeck.history import History
from tapedeck.looks import IMAGES, LOOK_FILE, VIDEOS, Looks, clean
from tapedeck.media import MediaServer, kind_of
from tapedeck.places import Place, PlaceError

if TYPE_CHECKING:
    from tapedeck.downloads import DownloadQueue


class LookCalls:
    _looks: Looks
    _media: MediaServer
    _desktop: Desktop
    _window: webview.Window | None

    def save_look(self, look: dict) -> None:
        self._looks.use(look)
        self._show_look()

    def preview_window(self, corner: int, opacity: int) -> None:
        """Round and fade the real window while a slider is being moved."""
        self._desktop.set_look(min(max(0, int(corner)), 40), min(max(40, int(opacity)), 100))

    def background_link(self, name: str) -> str | None:
        path = self._looks.background(name)
        return self._media.link(path) if path else None

    def choose_background(self) -> str | None:
        """Ask for a picture or video. Returns the name of Tapedeck's copy."""
        endings = ";".join(f"*.{ending}" for ending in IMAGES + VIDEOS)
        picked = self._window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=(f"Pictures and videos ({endings})",)
        )
        return self._looks.add_background(Path(picked[0])) if picked else None

    def save_look_as(self, name: str, look: dict) -> list[dict]:
        return self._looks.save_as(name, look)

    def remove_look(self, name: str) -> list[dict]:
        return self._looks.remove(name)

    def export_look(self, name: str, look: dict) -> str | None:
        safe = "".join(c for c in name if c.isalnum() or c in " -_").strip() or "My theme"
        picked = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=safe + LOOK_FILE,
            file_types=(f"Tapedeck theme (*{LOOK_FILE})",),
        )
        if not picked:
            return None
        target = Path(picked if isinstance(picked, str) else picked[0])
        self._looks.export(name, look, target)
        return str(target)

    def import_look(self) -> dict | None:
        picked = self._window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=(f"Tapedeck theme (*{LOOK_FILE})",)
        )
        if not picked:
            return None
        return {"entry": self._looks.read_file(Path(picked[0])), "saved": self._looks.saved}

    def tidy_look(self, look: dict) -> dict:
        return clean(look)

    def fonts(self) -> list[str]:
        return sorted(set(self._desktop.fonts()), key=str.casefold)

    def _show_look(self) -> None:
        look = self._looks.current
        self._desktop.set_look(look["window_corner"], look["window_opacity"])


class WindowCalls:
    _desktop: Desktop

    def drag_window(self) -> None:
        self._desktop.drag()

    def resize_window(self, edge: str) -> None:
        self._desktop.resize(edge)

    def minimize_window(self) -> None:
        self._desktop.minimize()

    def maximize_window(self) -> bool:
        return self._desktop.toggle_maximize()

    def rest_window(self) -> None:
        """The page has nothing to do while it's out of sight."""
        self._desktop.rest()

    def close_window(self) -> None:
        self._desktop.close()

    def quit(self) -> None:
        self._desktop.quit()

    def pin_window(self, on: bool) -> None:
        self._desktop.pin(on)

    def mini_window(self, on: bool) -> None:
        self._desktop.mini(on)

    def clipboard(self) -> str:
        return self._desktop.clipboard_text()


class PlayerCalls:
    _history: History
    _queue: "DownloadQueue"
    _media: MediaServer

    def play(self, source: str, item_id: int | str) -> list[dict]:
        """The files of a download or a history entry that can be played."""
        files = [path for path in self._files_of(source, item_id) if self._playable(path)]
        if not files:
            raise ValueError("Those files got moved or deleted")
        return [
            {"name": path.stem, "kind": kind_of(path), "link": self._media.link(path)}
            for path in files
        ]

    def open_file(self, source: str, item_id: int | str, position: int) -> None:
        """Open a file in the program the user normally plays it with."""
        files = [path for path in self._files_of(source, item_id) if self._playable(path)]
        path = files[position]
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])

    def overview(self, place: dict) -> dict:
        """What the numbers and recent downloads on the first tab show."""
        entries = self._history.entries()
        try:
            free = shutil.disk_usage(Place.from_dict(place).resolve()).free
        except (OSError, PlaceError):
            free = None
        recent = [self._with_picture(entry) for entry in entries[:8]]
        return {"free": free, "count": len(entries), "recent": recent}

    def _playable(self, path: Path) -> bool:
        return kind_of(path) in ("video", "audio") and path.is_file()

    def _files_of(self, source: str, item_id: int | str) -> list[Path]:
        if source == "download":
            return self._queue.get(item_id).files
        return [Path(file) for file in self._history.get(item_id)["files"]]

    def _with_picture(self, entry: dict) -> dict:
        picture = self._history.picture(entry["id"])
        return entry | {"picture": self._media.link(picture) if picture.is_file() else None}


def make_picture(source: Path, target: Path) -> None:
    """A small picture of a video, or the cover of a song. Leaves nothing if there is none."""
    target.parent.mkdir(parents=True, exist_ok=True)
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    with tempfile.TemporaryDirectory(prefix="tapedeck-") as folder:
        draft = Path(folder) / "picture.jpg"
        # Two seconds in, since many videos start black. Covers and short clips have no such spot.
        for skip in (["-ss", "2"], []):
            command = ["ffmpeg", "-v", "error", *skip, "-i", str(source), "-an"]
            command += ["-frames:v", "1", "-vf", "scale=320:-2", "-y", str(draft)]
            try:
                subprocess.run(command, timeout=20, capture_output=True, **hidden)
            except (OSError, subprocess.TimeoutExpired):
                return
            if draft.is_file() and draft.stat().st_size:
                shutil.move(draft, target)
                return
