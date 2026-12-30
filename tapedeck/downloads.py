"""Looking up links and running downloads in the background."""

import logging
import re
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, DownloadError

from tapedeck.formats import Choice, Extras, ytdlp_options

log = logging.getLogger(__name__)

# Unfinished files live in a folder with this prefix inside the destination.
WORK_PREFIX = ".tapedeck-"

# Shared by lookups and downloads. A link to a video that happens to be
# playing from a playlist means that video, not the whole playlist.
BASE_OPTIONS = {"noplaylist": True, "quiet": True, "noprogress": True}

STAGES = {
    "ExtractAudio": "Converting audio",
    "VideoConvertor": "Converting video",
    "VideoRemuxer": "Finishing up",
    "Merger": "Joining video and audio",
    "Metadata": "Adding details",
    "EmbedThumbnail": "Adding cover image",
}


class YtdlpLog:
    """Forwards yt-dlp's output to logging and remembers the last error."""

    def __init__(self):
        self.last_error = ""

    def debug(self, message):
        log.debug(message)

    info = debug

    def warning(self, message):
        log.warning(message)

    def error(self, message):
        log.error(message)
        self.last_error = message


def readable_error(message: str) -> str:
    message = re.sub(r"\x1b\[[0-9;]*m", "", message)
    message = re.sub(r"^ERROR:\s*", "", message.strip())
    message = re.sub(r"^\[[^\]]+\]\s*(\S+:\s+)?", "", message)
    message = message.split("; please report this issue")[0]
    return message.strip() or "The download failed."


def look_up(url: str) -> dict:
    """Describe a link: title, channel, length and available resolutions."""
    options = BASE_OPTIONS | {"extract_flat": "in_playlist", "logger": YtdlpLog()}
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

    entries = info.get("entries")
    if entries is not None:
        entries = [entry for entry in entries if entry]
    thumbnail = info.get("thumbnail") or next(
        (t["url"] for t in reversed(info.get("thumbnails") or []) if t.get("url")), None
    )
    return {
        "title": info.get("title") or url,
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration"),
        "live": info.get("live_status") == "is_live",
        "thumbnail": thumbnail,
        "count": None if entries is None else len(entries),
        "resolutions": resolutions(info.get("formats") or []),
    }


def resolutions(formats: list[dict]) -> list[int]:
    """Distinct video sizes, largest first. Portrait video counts by its width."""
    sizes = {
        min(f["width"], f["height"]) if f.get("width") else f["height"]
        for f in formats
        if f.get("height") and f.get("vcodec") != "none"
    }
    return sorted(sizes, reverse=True)


@dataclass
class Download:
    id: int
    url: str
    title: str
    folder: Path
    choice: Choice
    filename: str
    extras: Extras
    state: str = "queued"  # queued, working, done, failed or cancelled
    stage: str = "Waiting"
    percent: float = 0
    speed: float | None = None
    eta: float | None = None
    files: list[Path] = field(default_factory=list)
    stop: threading.Event = field(default_factory=threading.Event)

    @property
    def active(self) -> bool:
        return self.state in ("queued", "working")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "folder": str(self.folder),
            "format": self.choice.format,
            "state": self.state,
            "stage": self.stage,
            "percent": round(self.percent, 1),
            "speed": self.speed,
            "eta": self.eta,
        }


class DownloadQueue:
    def __init__(self, parallel: int = 2):
        self._ids = count(1)
        self._downloads: dict[int, Download] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=parallel, thread_name_prefix="download")

    def add(self, **details) -> Download:
        download = Download(id=next(self._ids), **details)
        with self._lock:
            self._downloads[download.id] = download
        self._pool.submit(self._run, download)
        return download

    def get(self, download_id: int) -> Download:
        with self._lock:
            return self._downloads[download_id]

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [d.to_dict() for d in reversed(self._downloads.values())]

    def cancel(self, download_id: int) -> None:
        download = self.get(download_id)
        download.stop.set()
        if download.state == "queued":
            download.state, download.stage = "cancelled", "Cancelled"
        elif download.state == "working":
            download.stage = "Cancelling"

    def clear_finished(self) -> None:
        with self._lock:
            self._downloads = {i: d for i, d in self._downloads.items() if d.active}

    def shut_down(self) -> None:
        with self._lock:
            for download in self._downloads.values():
                download.stop.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _run(self, download: Download) -> None:
        if download.stop.is_set():
            return
        download.state, download.stage = "working", "Starting"
        try:
            skipped = self._fetch(download)
        except DownloadCancelled:
            download.state, download.stage = "cancelled", "Cancelled"
        except DownloadError as error:
            download.state, download.stage = "failed", readable_error(str(error))
        except OSError as error:
            log.exception("Could not save %s", download.url)
            download.state = "failed"
            download.stage = f"Couldn't save to {download.folder}: {error.strerror or error}"
        except Exception as error:
            log.exception("Download failed: %s", download.url)
            download.state, download.stage = "failed", readable_error(str(error))
        else:
            download.state, download.percent = "done", 100
            download.stage = "Saved, but some videos were skipped" if skipped else "Saved"
        finally:
            download.speed = download.eta = None

    def _fetch(self, download: Download) -> bool:
        """Download into a scratch folder, then move the finished files out.

        Cancelled or failed downloads leave nothing behind this way, and an
        existing file with the same name is never touched.
        """
        work = Path(tempfile.mkdtemp(prefix=WORK_PREFIX, dir=download.folder))
        finished: list[Path] = []
        output = YtdlpLog()
        progress = Progress(download)
        options = ytdlp_options(download.choice, download.extras) | {
            "outtmpl": download.filename,
            "paths": {"home": str(work)},
            "logger": output,
            "progress_hooks": [progress.on_download],
            "postprocessor_hooks": [progress.on_postprocess],
            "post_hooks": [lambda path: finished.append(Path(path))],
            # Lets a playlist carry on when one of its videos is unavailable.
            "ignoreerrors": "only_download",
        }
        try:
            with YoutubeDL(BASE_OPTIONS | options) as ydl:
                failed = ydl.download([download.url])
            progress.check_stopped()
            if not finished:
                raise DownloadError(output.last_error)
            with self._lock:
                for path in finished:
                    target = free_name(download.folder / path.relative_to(work))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    path.rename(target)
                    download.files.append(target)
            return bool(failed)
        finally:
            shutil.rmtree(work, ignore_errors=True)


class Progress:
    """Turns yt-dlp's hooks into one progress bar per download."""

    def __init__(self, download: Download):
        self.download = download
        self.item = None

    def check_stopped(self) -> None:
        if self.download.stop.is_set():
            raise DownloadCancelled

    def on_download(self, event: dict) -> None:
        self.check_stopped()
        download, info = self.download, event["info_dict"]

        item = info.get("playlist_index")
        if item != self.item:
            self.item, download.percent = item, 0

        total = event.get("total_bytes") or event.get("total_bytes_estimate")
        if event["status"] == "finished":
            share = 1.0
        else:
            share = min(1.0, event.get("downloaded_bytes", 0) / total) if total else 0.0

        # Video and audio usually arrive as two files. Video is nearly all of it.
        what = "video"
        if download.choice.kind == "audio":
            what = "audio"
        elif info.get("vcodec") == "none":
            what, share = "audio", 0.9 + share * 0.1
        elif info.get("acodec") == "none":
            share *= 0.9

        position = f" {item} of {info.get('n_entries')}" if item and info.get("n_entries") else ""
        download.stage = f"Downloading {what}{position}"
        download.percent = max(download.percent, share * 100)
        download.speed, download.eta = event.get("speed"), event.get("eta")

    def on_postprocess(self, event: dict) -> None:
        self.check_stopped()
        if event["status"] == "started" and event["postprocessor"] in STAGES:
            self.download.stage = STAGES[event["postprocessor"]]
            self.download.speed = self.download.eta = None


def free_name(path: Path) -> Path:
    """Return `path`, or `name (2).ext` and so on if it's taken."""
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate
