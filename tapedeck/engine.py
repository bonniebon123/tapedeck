"""Everything that needs yt-dlp: finding things, matching songs and downloading.

Loading this takes about as much memory as the rest of the app's Python together,
so app.py leaves it until the first link or search.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from tapedeck import spotify, youtube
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
from tapedeck.matching import Matcher
from tapedeck.settings import Settings


class Engine:
    def __init__(
        self,
        parallel: int,
        on_saved: Callable[[Download], None],
        on_finished: Callable[[Download], None],
    ):
        self._matcher = Matcher()
        self._matching = ThreadPoolExecutor(8, thread_name_prefix="matching")
        self._listing: tuple[str, spotify.Listing] | None = None  # the last Spotify link read
        self.queue = DownloadQueue(parallel, self._matcher, on_saved, on_finished)

    def look_up(self, url: str, settings: Settings) -> dict:
        try:
            if spotify.is_spotify(url):
                return describe_spotify(self._read_spotify(url))
            return look_up(url, settings.ytdlp_options())
        except Exception as error:
            raise ValueError(readable_error(str(error))) from None

    def search(self, query: str, kind: str, count: int, settings: Settings) -> list[dict]:
        try:
            return youtube.search(query, kind, count, request_options(settings))
        except Exception as error:
            raise ValueError(readable_error(str(error))) from None

    def songs(self, url: str, settings: Settings) -> list[dict]:
        """The songs behind a Spotify link. Starts matching them in the background."""
        songs = self._read_spotify(url).songs
        options = request_options(settings)
        for song in songs:
            self._matching.submit(self._matcher.matches, song, options)
        return [{"id": song.id, "name": song.name, "seconds": song.seconds} for song in songs]

    def matches(self, song_ids: list[str]) -> dict[str, list[dict]]:
        """What has been found so far. Songs that are still being looked up are missing."""
        found = self._matcher.found(song_ids)
        return {song_id: [asdict(match) for match in matches] for song_id, matches in found.items()}

    def download(
        self,
        url: str,
        title: str,
        choice: Choice,
        folder: Path,
        settings: Settings,
        picks: dict | None = None,
    ) -> None:
        if spotify.is_spotify(url) and choice.kind != "audio":
            raise ValueError("Spotify links can only be saved as audio.")
        self.queue.add(
            url=url,
            title=title or url[:200],
            folder=folder,
            choice=choice,
            filename=settings.filename,
            extras=Extras(
                metadata=settings.embed_metadata,
                thumbnail=settings.embed_thumbnail,
                overrides=settings.ytdlp_options(),
            ),
            own_folder=settings.list_folders,
            picks=picks or {},
        )

    def shut_down(self) -> None:
        self._matching.shutdown(wait=False, cancel_futures=True)
        self.queue.shut_down()

    def _read_spotify(self, url: str) -> spotify.Listing:
        if not self._listing or self._listing[0] != url:
            self._listing = (url, spotify.read(url))
        return self._listing[1]


def request_options(settings: Settings) -> dict:
    return BASE_OPTIONS | settings.ytdlp_options() | {"logger": YtdlpLog()}
