import pytest

from tapedeck import spotify
from tapedeck.spotify import Song, SpotifyError, SpotifyTags, best_match, parse

SONG = Song("1", "Cut To The Feeling", ("Carly Rae Jepsen",), 208)


def video(title, channel="Carly Rae Jepsen", duration=208, url="match"):
    return {"title": title, "channel": channel, "duration": duration, "url": url}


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


def test_studio_recording_wins():
    results = [
        video("Carly Rae Jepsen - Cut To The Feeling (Lyrics)", "Lyrics Hub", url="lyrics"),
        video("Cut To The Feeling", "Carly Rae Jepsen - Topic", 207, url="studio"),
    ]
    assert best_match(SONG, results) == "studio"


@pytest.mark.parametrize(
    "result",
    [
        video("Cut To The Feeling (Live)"),
        video("Cut To The Feeling", duration=400),
        video("Run Away With Me"),
        video("Cut To The Feeling", channel="Somebody Else"),
    ],
)
def test_wrong_versions_are_refused(result):
    assert best_match(SONG, [result]) is None


def test_live_songs_can_match_live_videos():
    song = Song("1", "Hello (Live)", ("Adele",), 200)
    assert best_match(song, [video("Hello (Live)", "Adele", 200)]) == "match"


def test_tags_replace_the_video_details():
    _, info = SpotifyTags(SONG, 2, 5).run({"title": "official video HD", "id": "xyz"})
    assert info["title"] == "Carly Rae Jepsen - Cut To The Feeling"
    assert (info["playlist_index"], info["n_entries"], info["id"]) == (2, 5, "xyz")


def test_other_spotify_links_are_explained():
    with pytest.raises(SpotifyError, match="songs, albums and playlists"):
        spotify.read("https://open.spotify.com/artist/6sFIWsNpZYqfjUpaCgueju")
