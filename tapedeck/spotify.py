"""Spotify links.

Spotify's own audio is copy-protected and is never downloaded. This reads what
a public link lists, finds each song on YouTube, and tags the result with
Spotify's title, artists and cover.
"""

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace

from yt_dlp import YoutubeDL
from yt_dlp.postprocessor import PostProcessor

LINK = re.compile(
    r"https?://open\.spotify\.com/(?:intl-[\w-]+/)?(track|album|playlist)/([A-Za-z0-9]+)", re.I
)
PAGE_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

# Spotify's public page stops here, even when the playlist goes on.
MOST_SONGS = 100

# Versions to avoid, unless the song's own title says it is one.
OTHER_VERSIONS = (
    "live", "cover", "karaoke", "instrumental", "remix", "slowed", "sped", "nightcore", "8d",
    "reaction", "tutorial",
)  # fmt: skip
LENGTH_TOLERANCE = 12  # seconds


class SpotifyError(Exception):
    """The link can't be used. The message is shown to the user."""


@dataclass(frozen=True)
class Song:
    id: str
    title: str
    artists: tuple[str, ...]
    seconds: float
    album: str | None = None
    number: int | None = None
    cover: str | None = None
    released: str | None = None  # YYYYMMDD

    @property
    def name(self) -> str:
        return f"{', '.join(self.artists)} - {self.title}"


@dataclass(frozen=True)
class Listing:
    kind: str
    title: str
    by: str
    cover: str | None
    songs: list[Song] = field(default_factory=list)


def is_spotify(url: str) -> bool:
    return "spotify.com/" in url.lower() or "spotify.link/" in url.lower()


def read(url: str) -> Listing:
    match = LINK.match(url.strip())
    if not match:
        raise SpotifyError("Only links to Spotify songs, albums and playlists work.")
    return parse(_page_data(match[1].lower(), match[2]))


def with_details(song: Song) -> Song:
    """Fill in the cover and release date, which playlists leave out."""
    if song.cover:
        return song
    try:
        full = parse(_page_data("track", song.id)).songs[0]
    except SpotifyError:
        return song
    return replace(song, cover=full.cover, released=full.released)


def _page_data(kind: str, spotify_id: str) -> dict:
    request = urllib.request.Request(
        f"https://open.spotify.com/embed/{kind}/{spotify_id}",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            page = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise SpotifyError("Spotify has nothing public at that link.") from error
        raise SpotifyError(f"Spotify answered with an error ({error.code}).") from error
    except OSError as error:
        raise SpotifyError("Couldn't reach Spotify.") from error

    try:
        return json.loads(PAGE_DATA.search(page)[1])["props"]["pageProps"]["state"]["data"][
            "entity"
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise SpotifyError("Spotify has nothing public at that link.") from error


def parse(entity: dict) -> Listing:
    kind, title, cover = entity["type"], entity["title"], _cover(entity)
    released = ((entity.get("releaseDate") or {}).get("isoString") or "")[:10].replace("-", "")

    if kind == "track":
        artists = tuple(artist["name"] for artist in entity["artists"])
        song = Song(
            entity["id"], title, artists, entity["duration"] / 1000,
            cover=cover, released=released or None,
        )  # fmt: skip
        return Listing(kind, title, ", ".join(artists), cover, [song])

    album = kind == "album"
    songs = [
        Song(
            id=item["uri"].rsplit(":", 1)[-1],
            title=item["title"],
            artists=tuple(name.strip() for name in item["subtitle"].split(",\u00a0")),
            seconds=item["duration"] / 1000,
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


def find_on_youtube(song: Song, options: dict) -> str | None:
    """The best matching video, or None if nothing is close enough."""
    with YoutubeDL(options | {"extract_flat": True}) as ydl:
        results = ydl.extract_info(f"ytsearch10:{song.name}", download=False) or {}
    return best_match(song, results.get("entries") or [])


def best_match(song: Song, results: list[dict]) -> str | None:
    ranked = [
        (score, video["url"]) for video in results if (score := _score(song, video)) is not None
    ]
    return max(ranked, key=lambda pair: pair[0])[1] if ranked else None


def _score(song: Song, video: dict) -> float | None:
    found, channel = _words(video.get("title")), _words(video.get("channel"))
    # "Song (feat. Someone) - Remastered" is usually listed as just "Song".
    wanted = _words(re.split(r"\s*[(\[]|\s+-\s+", song.title)[0]) or _words(song.title)
    artist = _words(song.artists[0])
    off_by = abs((video.get("duration") or 0) - song.seconds)

    if off_by > LENGTH_TOLERANCE or not wanted <= found or not artist & (found | channel):
        return None
    if any(word in found and word not in _words(song.title) for word in OTHER_VERSIONS):
        return None

    score = -off_by
    if "topic" in channel:  # YouTube's own uploads of the studio recording
        score += 10
    if artist <= channel:
        score += 5
    return score


def _words(text: str | None) -> set[str]:
    return set(re.findall(r"\w+", (text or "").lower().replace("'", "").replace("\u2019", "")))


class SpotifyTags(PostProcessor):
    """Swaps the video's details for the song's, before anything is saved."""

    def __init__(self, song: Song, position: int, total: int):
        super().__init__()
        self.song, self.position, self.total = song, position, total

    def run(self, info):
        song = self.song
        info.update(
            title=song.name,
            track=song.title,
            artists=list(song.artists),
            artist=", ".join(song.artists),
            channel=song.artists[0],
            uploader=song.artists[0],
            album=song.album,
            track_number=song.number,
            upload_date=song.released,
            description=None,
            chapters=None,
        )
        if song.cover:
            info["thumbnails"] = [{"id": "cover", "url": song.cover}]
            info["thumbnail"] = song.cover
        if self.total > 1:
            info.update(playlist_index=self.position, n_entries=self.total)
        return [], info
