"""Finding a Spotify song on YouTube.

YouTube Music is asked first, because it knows the artist, album and length of
each recording. Ordinary YouTube search is the fallback.
"""

import logging
import re
import threading
import unicodedata
from dataclasses import dataclass

from yt_dlp import YoutubeDL
from ytmusicapi import YTMusic

from tapedeck.spotify import Song

log = logging.getLogger(__name__)

# Words that mark a different recording. The song and the match must agree on them.
VERSIONS = {
    "live", "cover", "karaoke", "instrumental", "remix", "slowed", "sped", "nightcore", "8d",
    "reaction", "tutorial", "acoustic", "demo", "acapella", "originally", "tribute", "mashup",
}  # fmt: skip
LENGTH_TOLERANCE = 12  # seconds
CHOICES = 6


@dataclass(frozen=True)
class Match:
    url: str
    title: str
    by: str
    seconds: float
    album: str | None = None
    explicit: bool | None = None
    fit: str = "poor"  # sure, check or poor; poor ones are never picked automatically


class Matcher:
    """Looks songs up and remembers the answers, so checking first costs nothing extra."""

    def __init__(self):
        self._found: dict[str, list[Match]] = {}
        self._local = threading.local()

    def matches(self, song: Song, options: dict) -> list[Match]:
        """Possible videos for a song, best first."""
        if not self._found.get(song.id):
            found = rank(song, self._youtube_music(song))
            if not found or found[0].fit == "poor":
                found = rank(song, [*found, *_youtube(song, options)])
            self._found[song.id] = found[:CHOICES]
        return self._found[song.id]

    def usable(self, song: Song, options: dict) -> list[Match]:
        """The matches good enough to download without asking."""
        return [match for match in self.matches(song, options) if match.fit != "poor"]

    def found(self, song_ids: list[str]) -> dict[str, list[Match]]:
        """Answers that are already in, for showing progress."""
        return {song_id: self._found[song_id] for song_id in song_ids if song_id in self._found}

    def _youtube_music(self, song: Song) -> list[Match]:
        if not hasattr(self._local, "client"):
            self._local.client = YTMusic()
        try:
            results = self._local.client.search(_query(song), filter="songs", limit=10)
        except Exception:  # the library raises many kinds when YouTube changes something
            log.warning("YouTube Music search failed", exc_info=True)
            return []
        return [
            Match(
                url=f"https://www.youtube.com/watch?v={result['videoId']}",
                title=result["title"],
                by=", ".join(artist["name"] for artist in result.get("artists") or []),
                seconds=result.get("duration_seconds") or 0,
                album=(result.get("album") or {}).get("name"),
                explicit=result.get("isExplicit"),
            )
            for result in results
            if result.get("videoId")
        ]


def _query(song: Song) -> str:
    return f"{' '.join(song.artists[:2])} {song.title}"


def _youtube(song: Song, options: dict) -> list[Match]:
    try:
        with YoutubeDL(options | {"extract_flat": True}) as ydl:
            results = ydl.extract_info(f"ytsearch10:{_query(song)}", download=False) or {}
    except Exception:
        log.warning("YouTube search failed", exc_info=True)
        return []
    return [
        Match(
            url=video["url"],
            title=video.get("title") or "",
            by=(video.get("channel") or "").removesuffix(" - Topic"),
            seconds=video.get("duration") or 0,
        )
        for video in results.get("entries") or []
    ]


def rank(song: Song, matches: list[Match]) -> list[Match]:
    """Judge every match and sort them, best first."""
    judged = {match.url: _judge(song, match) for match in matches}
    ordered = sorted(judged.values(), key=lambda pair: pair[0], reverse=True)
    return [match for _, match in ordered]


def _judge(song: Song, match: Match) -> tuple[float, Match]:
    wanted, found = words(song.title), words(match.title)
    core = words(re.split(r"\s*[(\[]|\s+-\s+", song.title)[0]) or wanted
    by = words(match.by)
    off_by = abs(match.seconds - song.seconds)
    # Plain YouTube videos often put the artist in the title instead.
    main_artist = words(song.artists[0]) <= (by | found)
    any_artist = any(words(artist) <= (by | found) for artist in song.artists)

    acceptable = (
        off_by <= LENGTH_TOLERANCE
        and core <= found
        and any_artist
        and wanted & VERSIONS == found & VERSIONS
    )
    same_album = bool(song.album and match.album and words(song.album) == words(match.album))
    same_wording = len(wanted & found) / (len(wanted | found) or 1)

    score = (
        (1000 if acceptable else 0)
        - 2 * min(off_by, 60)
        + 10 * same_wording
        + (8 if same_album else 0)
        + (6 if match.explicit == song.explicit else 0)
        + (5 if main_artist else 0)
        + (4 if match.album else 0)  # a proper release rather than a video
    )
    if not acceptable:
        fit = "poor"
    elif off_by <= 3 and main_artist and match.album:
        fit = "sure"
    else:
        fit = "check"
    return score, Match(**{**match.__dict__, "fit": fit})


def words(text: str | None) -> set[str]:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(letter for letter in text if not unicodedata.combining(letter)).lower()
    return set(re.findall(r"\w+", re.sub(r"['\u2019]", "", text)))
