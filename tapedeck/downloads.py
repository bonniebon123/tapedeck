"""Looking up links and running downloads in the background."""

import base64
import logging
import re
import shutil
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.postprocessor import PostProcessor
from yt_dlp.utils import DownloadCancelled, DownloadError, sanitize_filename

from tapedeck import spotify, youtube
from tapedeck.formats import Choice, Extras, ytdlp_options
from tapedeck.matching import Matcher
from tapedeck.media import kind_of

log = logging.getLogger(__name__)

# Unfinished files live in a folder with this prefix inside the destination.
WORK_PREFIX = ".tapedeck-"

# How many videos or songs of one playlist to download side by side.
ITEMS_AT_ONCE = 4

MATCHES_TO_TRY = 3

# Shared by lookups and downloads. A link to a video that happens to be
# playing from a playlist means that video, not the whole playlist.
BASE_OPTIONS = {"noplaylist": True, "quiet": True, "noprogress": True}

LARGEST_PICTURE = 5_000_000  # bytes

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
    message, *advice = re.split(
        r"(?i)(?:[.,;]?\s+If it is not, then)?[.,;]?\s+use --cookies", message, maxsplit=1
    )
    if advice:
        message += ". Try picking your browser under Cookies in the settings."
    if "unable to obtain file audio codec" in message:
        message = "This video has no sound"
    if message.startswith("Requested format is not available"):
        message = "That format isn't available for this link"
    return message.strip() or "Download failed"


def look_up(url: str, extra_options: dict | None = None) -> dict:
    """Describe a link: title, channel, length and available resolutions."""
    options = {"extract_flat": "in_playlist", "logger": YtdlpLog()}
    with YoutubeDL(BASE_OPTIONS | (extra_options or {}) | options) as ydl:
        info = ydl.extract_info(url, download=False)
        thumbnail = info.get("thumbnail") or next(
            (t["url"] for t in reversed(info.get("thumbnails") or []) if t.get("url")), None
        )
        picture = embed_picture(ydl, thumbnail)

    entries = info.get("entries")
    if entries is not None:
        entries = [entry for entry in entries if entry]
    return {
        "title": info.get("title") or url,
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration"),
        "live": info.get("live_status") == "is_live",
        "thumbnail": picture,
        "count": None if entries is None else len(entries),
        "resolutions": resolutions(info.get("formats") or []),
    }


def describe_spotify(listing: spotify.Listing) -> dict:
    single = listing.kind == "track"
    note = "Spotify songs get downloaded from YouTube."
    if listing.kind == "playlist" and len(listing.songs) >= spotify.MOST_SONGS:
        note += (
            f" Only the first {spotify.MOST_SONGS} songs show up from a link. {spotify.COPY_TIP}"
        )
    return {
        "title": listing.title,
        "channel": listing.by,
        "duration": listing.songs[0].seconds if single else None,
        "live": False,
        "thumbnail": listing.cover,
        "count": None if single else len(listing.songs),
        "unit": "songs",
        "resolutions": [],
        "note": note,
        "songs": len(listing.songs),
    }


def embed_picture(ydl: YoutubeDL, url: str | None) -> str | None:
    """Fetch a thumbnail as a data link. Instagram refuses to show them inside other pages."""
    if not url:
        return None
    try:
        with ydl.urlopen(url) as response:
            kind = response.headers.get("Content-Type", "image/jpeg").split(";")[0]
            data = response.read(LARGEST_PICTURE + 1)
    except Exception:
        log.warning("Could not load the thumbnail", exc_info=True)
        return None
    if not kind.startswith("image/") or len(data) > LARGEST_PICTURE:
        return None
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def resolutions(formats: list[dict]) -> list[int]:
    """Distinct video sizes, largest first. Portrait video counts by its width."""
    sizes = {
        min(f["width"], f["height"]) if f.get("width") else f["height"]
        for f in formats
        if f.get("height") and f.get("vcodec") != "none"
    }
    return sorted(sizes, reverse=True)


@dataclass
class Item:
    """One file to fetch. A plain link is a single item, a playlist has many."""

    name: str
    url: str | None = None  # a Spotify song has none until it's matched
    song: spotify.Song | None = None
    details: dict = field(default_factory=dict)  # what the playlist says about it
    saved: bool = False
    problem: str = ""


@dataclass
class Download:
    id: int
    url: str
    title: str
    folder: Path
    choice: Choice
    filename: str
    extras: Extras
    own_folder: bool = False  # put playlists in a folder named after them
    # Spotify song id -> the video to use, or None to leave the song out
    picks: dict[str, str | None] = field(default_factory=dict)

    items: list[Item] | None = None  # unknown until the link has been read
    many: bool = False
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

    def missed(self) -> list[str]:
        """The parts of a playlist that weren't saved, and why."""
        if not self.many:
            return []
        missing = [item for item in self.items if not item.saved]
        return [f"{i.name}: {i.problem}" if i.problem else i.name for i in missing]

    def check_stopped(self) -> None:
        if self.stop.is_set():
            raise DownloadCancelled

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
            "saved": len(self.files),
            "playable": any(kind_of(path) in ("video", "audio") for path in self.files),
            "missed": [] if self.active else self.missed(),
        }


class DownloadQueue:
    def __init__(
        self,
        parallel: int = 2,
        matcher: Matcher | None = None,
        on_saved: Callable[[Download], None] | None = None,
        on_finished: Callable[[Download], None] | None = None,
    ):
        self._matcher = matcher or Matcher()
        self._on_saved = on_saved
        self._on_finished = on_finished  # also called when it failed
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

    def retry(self, download_id: int) -> None:
        """Start again, with only what's missing if part of a playlist was saved."""
        download = self.get(download_id)
        if download.active:
            return
        if download.many:
            download.items = [item for item in download.items if not item.saved]
        download.stop = threading.Event()
        download.state, download.stage, download.percent = "queued", "Waiting", 0
        self._pool.submit(self._run, download)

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
        before = len(download.files)
        try:
            stage = self._fetch(download)
        except DownloadCancelled:
            saved = len(download.files)
            download.stage = f"Cancelled, {saved} already saved" if saved else "Cancelled"
            download.state = "cancelled"
        except OSError as error:
            log.exception("Could not save %s", download.url)
            download.stage = f"Couldn't save to {download.folder}: {error.strerror or error}"
            download.state = "failed"
        except Exception as error:
            if not isinstance(error, DownloadError | spotify.SpotifyError):
                log.exception("Download failed: %s", download.url)
            download.stage = readable_error(str(error))
            download.state = "failed"
        else:
            download.stage, download.percent = stage, 100
            if download.title == download.url[:200] and download.files:
                download.title = download.files[0].stem  # it was started before it had a name
            if self._on_saved and len(download.files) > before:
                self._on_saved(download)
            download.state = "done"
        finally:
            download.speed = download.eta = None
            if self._on_finished and download.state in ("done", "failed"):
                self._on_finished(download)

    def _fetch(self, download: Download) -> str:
        """Fetch everything the link stands for. Returns a summary."""
        if download.items is None:
            self._read_items(download)
        items = download.items

        # Fetching a playlist again only gets what's new. Checked up front, so that
        # two videos in it that share a title don't count as each other.
        already = [item for item in items if download.many and self._is_there(download, item)]
        for item in already:
            item.saved = True
        wanted = [item for item in items if not item.saved]
        if not wanted:
            return "Already downloaded"

        # Files are finished in a scratch folder and moved out one by one, so a
        # cancelled or failed download leaves no half-finished files behind.
        work = Path(tempfile.mkdtemp(prefix=WORK_PREFIX, dir=download.folder))
        progress = Progress(download, len(wanted))

        def fetch_item(number: int) -> str | None:
            item = wanted[number]
            error = self._fetch_item(download, item, work / str(number), progress.item(number))
            item.problem = readable_error(error) if error else ""
            progress.finish(number)
            return error

        try:
            with ThreadPoolExecutor(min(ITEMS_AT_ONCE, len(wanted))) as pool:
                errors = [error for error in pool.map(fetch_item, range(len(wanted))) if error]
            download.check_stopped()
        finally:
            shutil.rmtree(work, ignore_errors=True)

        saved = sum(item.saved for item in wanted)
        if not saved and not already:
            raise DownloadError(errors[0] if errors else "")
        if not download.many:
            return "Saved, some items were skipped" if errors else "Saved"
        summary = [f"Saved {saved} of {len(items)}"]
        if already:
            summary.append(f"{len(already)} already downloaded")
        if saved < len(wanted):
            summary.append(f"{len(wanted) - saved} failed")
        return ", ".join(summary)

    def _read_items(self, download: Download) -> None:
        url = download.url
        if spotify.is_spotify(url):
            download.stage = "Reading the song list"
            listing = spotify.read(url)
            title, several = listing.title, listing.kind != "track"
            items = [
                Item(song.name, download.picks.get(song.id), song, spotify.song_details(song))
                for song in listing.songs
                if download.picks.get(song.id, "") is not None
            ]
        elif youtube.is_list(url):
            download.stage = "Reading the playlist"
            options = BASE_OPTIONS | download.extras.overrides | {"logger": YtdlpLog()}
            title, videos = youtube.read_list(url, options)
            several = True
            items = [
                Item(
                    name=video.get("title") or video["url"],
                    url=video["url"],
                    details={
                        key: video[key] for key in ("title", "id", "channel") if video.get(key)
                    },
                )
                for video in videos
            ]
        else:
            download.items = [Item(download.title, url)]
            return

        if not items:
            raise DownloadError("Nothing to download at that link")
        if download.title == url[:200]:
            download.title = title  # it was started before the link had been read
        if several:
            for number, item in enumerate(items, 1):
                item.details |= {
                    "playlist": title,
                    "playlist_title": title,
                    "playlist_index": number,
                    "n_entries": len(items),
                }
            if download.own_folder:
                download.folder /= (
                    sanitize_filename(title, restricted=False).strip(" .") or "Playlist"
                )
                download.folder.mkdir(exist_ok=True)
        download.items, download.many = items, several

    def _is_there(self, download: Download, item: Item) -> bool:
        options = {"quiet": True, "outtmpl": download.filename}
        with YoutubeDL(options) as ydl:
            name = ydl.prepare_filename(item.details | {"ext": download.choice.format})
        return (download.folder / name).exists()

    def _fetch_item(
        self, download: Download, item: Item, work: Path, progress: "ItemProgress"
    ) -> str | None:
        """Fetch one item. Returns what went wrong, if anything did."""
        download.check_stopped()
        output = YtdlpLog()
        if not item.song:
            tags = PlaylistTags(item.details) if download.many else None
            return self._fetch_video(download, item, item.url, tags, work, progress, output)

        # A video can turn out to be blocked, so there may be a second and third try.
        options = BASE_OPTIONS | download.extras.overrides | {"logger": output}
        tries = [(item.url, None)] if item.url else []
        tries = tries or [(m.url, m.album) for m in self._matcher.usable(item.song, options)]
        error = "No good match on YouTube. Check it by hand to pick one."
        listed = {k: v for k, v in item.details.items() if k.startswith(("playlist", "n_"))}
        for url, album in tries[:MATCHES_TO_TRY]:
            tags = spotify.SongTags(spotify.with_details(item.song, album), listed)
            error = self._fetch_video(download, item, url, tags, work, progress, output)
            if not error:
                break
        return error

    def _fetch_video(
        self,
        download: Download,
        item: Item,
        url: str,
        tags: PostProcessor | None,
        work: Path,
        progress: "ItemProgress",
        output: YtdlpLog,
    ) -> str | None:
        def move_out(finished: str) -> None:
            path = Path(finished)
            with self._lock:
                target = free_name(download.folder / path.relative_to(work))
                target.parent.mkdir(parents=True, exist_ok=True)
                path.rename(target)
                download.files.append(target)
                item.saved = True

        options = ytdlp_options(download.choice, download.extras) | {
            "outtmpl": download.filename,
            "paths": {"home": str(work)},
            "logger": output,
            "progress_hooks": [progress.on_download],
            "postprocessor_hooks": [progress.on_postprocess],
            "post_hooks": [move_out],
            # Lets a post with several videos carry on when one is unavailable.
            "ignoreerrors": "only_download",
        }
        with YoutubeDL(BASE_OPTIONS | options) as ydl:
            if tags:
                ydl.add_post_processor(tags, when="pre_process")
            failed = ydl.download([url])
        download.check_stopped()
        return (output.last_error or "Download failed") if failed or not item.saved else None


class PlaylistTags(PostProcessor):
    """Tells yt-dlp which playlist a video came from, for file names that use it."""

    def __init__(self, details: dict):
        super().__init__()
        self.details = {k: v for k, v in details.items() if k.startswith(("playlist", "n_"))}

    def run(self, info):
        info.update(self.details)
        return [], info


class Progress:
    """Combines the progress of every item into one bar."""

    def __init__(self, download: Download, total: int):
        self.download, self.total = download, total
        self.shares = [0.0] * total
        self.speeds = [0.0] * total
        self.finished = 0
        self._lock = threading.Lock()
        if download.many:
            self._describe()

    def item(self, number: int) -> "ItemProgress":
        return ItemProgress(self, number)

    def finish(self, number: int) -> None:
        with self._lock:
            self.finished += 1
            self.shares[number], self.speeds[number] = 1.0, 0.0
            if self.download.many:
                self._describe()

    def report(self, number: int, share: float, stage: str, speed=None, eta=None) -> None:
        self.shares[number], self.speeds[number] = share, speed or 0.0
        if self.download.many:
            self._describe()
        else:
            self.download.stage, self.download.eta = stage, eta
            self.download.percent, self.download.speed = share * 100, speed

    def _describe(self) -> None:
        if not self.download.stop.is_set():
            self.download.stage = f"Downloading, {self.finished} of {self.total} done"
        self.download.percent = sum(self.shares) / self.total * 100
        self.download.speed = sum(self.speeds) or None


class ItemProgress:
    """Receives yt-dlp's hooks for one item."""

    def __init__(self, progress: Progress, number: int):
        self.progress, self.number = progress, number
        self.part = None  # position in a post with several videos
        self.share = 0.0

    def on_download(self, event: dict) -> None:
        download, info = self.progress.download, event["info_dict"]
        download.check_stopped()

        part = None if download.many else info.get("playlist_index")
        if part != self.part:
            self.part, self.share = part, 0.0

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

        self.share = max(self.share, share)
        position = f" {part} of {info.get('n_entries')}" if part and info.get("n_entries") else ""
        stage = f"Downloading {what}{position}"
        self.progress.report(self.number, self.share, stage, event.get("speed"), event.get("eta"))

    def on_postprocess(self, event: dict) -> None:
        self.progress.download.check_stopped()
        if event["status"] == "started" and event["postprocessor"] in STAGES:
            self.progress.report(self.number, self.share, STAGES[event["postprocessor"]])


def free_name(path: Path) -> Path:
    """Return `path`, or `name (2).ext` and so on if it's taken."""
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate
