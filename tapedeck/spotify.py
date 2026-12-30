"""Reading Spotify links.

Spotify's own audio is copy-protected and is never downloaded. This only reads
what a public link lists. `matching.py` finds the songs on YouTube.
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

import requests
from yt_dlp.postprocessor import PostProcessor

log = logging.getLogger(__name__)

SPOTIFY = re.compile(r"spotify\.com/|spotify\.link/|spotify\.app\.link/|spotify:\w+:", re.I)
SHORT_LINK = re.compile(r"https?://(?:spotify\.link|spotify\.app\.link)/\S+", re.I)
# Matches web links and spotify:track:… codes. IDs are always 22 characters, which
# keeps links apart when several were pasted without anything between them.
ITEM = re.compile(r"\b(track|album|playlist|artist)[/:]([A-Za-z0-9]{22})")
PAGE_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

# Spotify's public page stops here, even when the playlist goes on.
MOST_SONGS = 100
COPY_TIP = (
    "In Spotify's desktop app, select the songs, press Ctrl+C and paste them here instead. "
    "That works for any number of songs, including private playlists and Liked Songs."
)


class SpotifyError(Exception):
    """The link can't be used. The message is shown to the user."""


@dataclass(frozen=True)
class Song:
    id: str
    title: str
    artists: tuple[str, ...]
    seconds: float
    explicit: bool = False
    album: str | None = None
    number: int | None = None
    cover: str | None = None
    released: str | None = None  # YYYYMMDD

    @property
    def name(self) -> str:
        return f"{', '.join(self.artists)} - {self.title}"


@dataclass(frozen=True)
class Listing:
    kind: str  # track, album, playlist, artist or selection
    title: str
    by: str
    cover: str | None
    songs: list[Song] = field(default_factory=list)


def is_spotify(text: str) -> bool:
    return bool(SPOTIFY.search(text))


def read(text: str) -> Listing:
    """Read one Spotify link, or a whole selection of songs copied from Spotify."""
    if short := SHORT_LINK.search(text):
        text = _expand(short[0])
    items = list(dict.fromkeys(ITEM.findall(text)))
    if not items:
        raise SpotifyError("Only links to Spotify songs, albums, playlists and artists work.")

    if len(items) == 1:
        try:
            return parse(_page_data(*items[0]))
        except SpotifyError as error:
            if items[0][0] != "playlist":
                raise
            raise SpotifyError(f"That playlist isn't public. {COPY_TIP}") from error
    return _read_selection([spotify_id for kind, spotify_id in items if kind == "track"])


def _read_selection(ids: list[str]) -> Listing:
    if not ids:
        raise SpotifyError("Paste one album, playlist or artist at a time.")

    def read_song(spotify_id: str) -> Song | None:
        try:
            return parse(_page_data("track", spotify_id)).songs[0]
        except SpotifyError:
            log.warning("Could not read Spotify song %s", spotify_id)
            return None

    with ThreadPoolExecutor(8) as pool:
        songs = [song for song in pool.map(read_song, ids) if song]
    if not songs:
        raise SpotifyError("Couldn't read any of those songs.")
    return Listing("selection", f"{len(songs)} songs from Spotify", "", songs[0].cover, songs)


def with_details(song: Song, album: str | None = None) -> Song:
    """Fill in the cover and release date, which playlists leave out."""
    song = replace(song, album=song.album or album)
    if song.cover:
        return song
    try:
        full = parse(_page_data("track", song.id)).songs[0]
    except SpotifyError:
        return song
    return replace(song, cover=full.cover, released=full.released)


def _get(url: str) -> requests.Response:
    try:
        return requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    except requests.RequestException as error:
        raise SpotifyError("Couldn't reach Spotify.") from error


def _expand(url: str) -> str:
    response = _get(url)
    return response.url if ITEM.search(response.url) else response.text


def _page_data(kind: str, spotify_id: str) -> dict:
    response = _get(f"https://open.spotify.com/embed/{kind}/{spotify_id}")
    if response.status_code not in (200, 404):
        raise SpotifyError(f"Spotify answered with an error ({response.status_code}).")
    response.encoding = "utf-8"
    try:
        props = json.loads(PAGE_DATA.search(response.text)[1])["props"]["pageProps"]
        return props["state"]["data"]["entity"]
    except (KeyError, TypeError, ValueError) as error:
        raise SpotifyError("Spotify has nothing public at that link.") from error


def parse(entity: dict) -> Listing:
    kind, title, cover = entity["type"], entity["title"], _cover(entity)
    released = ((entity.get("releaseDate") or {}).get("isoString") or "")[:10].replace("-", "")

    if kind == "track":
        song = Song(
            id=entity["id"],
            title=title,
            artists=tuple(artist["name"] for artist in entity["artists"]),
            seconds=entity["duration"] / 1000,
            explicit=bool(entity.get("isExplicit")),
            cover=cover,
            released=released or None,
        )
        return Listing(kind, title, ", ".join(song.artists), cover, [song])

    album = kind == "album"
    songs = [
        Song(
            id=item["uri"].rsplit(":", 1)[-1],
            title=item["title"],
            artists=tuple(name.strip() for name in item["subtitle"].split(",\u00a0")),
            seconds=item["duration"] / 1000,
            explicit=bool(item.get("isExplicit")),
            album=title if album else None,
            number=number if album else None,
            cover=cover if album else None,
            released=released or None,
        )
        for number, item in enumerate(entity.get("trackList") or [], 1)
        if item.get("entityType", "track") == "track"
    ]
    return Listing(kind, title, entity.get("subtitle") or "", cover, songs)


def _cover(entity: dict) -> str | None:
    images = (entity.get("visualIdentity") or {}).get("image") or []
    return max(images, key=lambda image: image.get("maxWidth") or 0)["url"] if images else None


class SongTags(PostProcessor):
    """Swaps the video's details for the song's, before anything is saved."""

    def __init__(self, song: Song, extra: dict | None = None):
        super().__init__()
        self.song, self.extra = song, extra or {}

    def run(self, info):
        info.update(song_details(self.song) | self.extra)
        info.update(description=None, chapters=None)
        if self.song.cover:
            info["thumbnails"] = [{"id": "cover", "url": self.song.cover}]
            info["thumbnail"] = self.song.cover
        return [], info


def song_details(song: Song) -> dict:
    return {
        "title": song.name,
        "track": song.title,
        "artists": list(song.artists),
        "artist": ", ".join(song.artists),
        "channel": song.artists[0],
        "uploader": song.artists[0],
        "album": song.album,
        "track_number": song.number,
        "upload_date": song.released,
    }
