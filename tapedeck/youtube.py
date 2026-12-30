"""YouTube search, and listing what's in a playlist or channel."""

from urllib.parse import quote_plus

from yt_dlp import YoutubeDL
from yt_dlp.extractor.youtube import YoutubePlaylistIE, YoutubeTabIE
from ytmusicapi import YTMusic

# YouTube's own search filters
FILTERS = {"videos": "EgIQAQ%3D%3D", "playlists": "EgIQAw%3D%3D"}


def is_list(url: str) -> bool:
    return YoutubeTabIE.suitable(url) or YoutubePlaylistIE.suitable(url)


def read_list(url: str, options: dict) -> tuple[str, list[dict]]:
    """The title and videos of a playlist or channel."""
    with YoutubeDL(options | {"extract_flat": "in_playlist"}) as ydl:
        info = ydl.extract_info(url, download=False)
    videos = [entry for entry in info.get("entries") or [] if entry and entry.get("url")]
    return info.get("title") or "Playlist", videos


def search(query: str, kind: str, count: int, options: dict) -> list[dict]:
    if kind == "music":
        return [
            {
                "url": f"https://www.youtube.com/watch?v={song['videoId']}",
                "title": song["title"],
                "by": ", ".join(artist["name"] for artist in song.get("artists") or []),
                "seconds": song.get("duration_seconds"),
                "thumbnail": (song.get("thumbnails") or [{}])[-1].get("url"),
            }
            for song in YTMusic().search(query, filter="songs", limit=count)[:count]
            if song.get("videoId")
        ]

    address = f"https://www.youtube.com/results?search_query={quote_plus(query)}&sp={FILTERS[kind]}"
    options = options | {"extract_flat": True, "playlist_items": f"1:{count}"}
    with YoutubeDL(options) as ydl:
        results = ydl.extract_info(address, download=False)
    return [
        {
            "url": item["url"],
            "title": item.get("title") or item["url"],
            "by": item.get("channel") or "",
            "seconds": item.get("duration"),
            "live": item.get("live_status") == "is_live",
            "views": item.get("view_count"),
            "thumbnail": (item.get("thumbnails") or [{}])[0].get("url"),
        }
        for item in results.get("entries") or []
        if item and item.get("url")
    ]
