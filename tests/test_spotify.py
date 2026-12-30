import pytest

from tapedeck import spotify
from tapedeck.spotify import Song, SongTags, SpotifyError, parse

SONG = Song("1", "Cut To The Feeling", ("Carly Rae Jepsen",), 208)
FIRST, SECOND = "11dFghVXANMlKmJXsNCbNl", "3TGRqZ0a2l1LRblBkJoaDx"


def track(spotify_id, title="Song"):
    return {
        "type": "track",
        "id": spotify_id,
        "title": title,
        "artists": [{"name": "Someone"}],
        "duration": 1000,
    }


def test_playlist_songs_keep_every_artist():
    listing = parse(
        {
            "type": "playlist",
            "title": "Hits",
            "subtitle": "Spotify",
            "trackList": [
                {
                    "uri": "spotify:track:abc",
                    "title": "Duet",
                    "subtitle": "Tyler, The Creator,\u00a0Someone",
                    "duration": 90_500,
                }
            ],
        }
    )
    assert listing.songs == [Song("abc", "Duet", ("Tyler, The Creator", "Someone"), 90.5)]


@pytest.mark.parametrize(
    "pasted",
    [
        # What a single-line text box makes of several copied links
        f"https://open.spotify.com/track/{FIRST}https://open.spotify.com/track/{SECOND}",
        f"spotify:track:{FIRST}\nspotify:track:{SECOND}\nspotify:track:{FIRST}",
    ],
)
def test_copied_songs_are_read_together(monkeypatch, pasted):
    monkeypatch.setattr(spotify, "_page_data", lambda kind, spotify_id: track(spotify_id))
    assert [song.id for song in spotify.read(pasted).songs] == [FIRST, SECOND]


def test_private_playlists_get_a_way_out(monkeypatch):
    def nothing(*_):
        raise SpotifyError("nothing")

    monkeypatch.setattr(spotify, "_page_data", nothing)
    with pytest.raises(SpotifyError, match="press Ctrl"):
        spotify.read(f"https://open.spotify.com/playlist/{FIRST}")


def test_other_spotify_links_are_explained():
    with pytest.raises(SpotifyError, match="songs, albums, playlists and artists"):
        spotify.read("https://open.spotify.com/show/6sFIWsNpZYqfjUpaCgueju")


def test_tags_replace_the_video_details():
    tags = SongTags(SONG, {"playlist_index": 2})
    _, info = tags.run({"title": "official video HD", "id": "xyz"})
    assert info["title"] == "Carly Rae Jepsen - Cut To The Feeling"
    assert (info["playlist_index"], info["id"]) == (2, "xyz")
