import pytest

from tapedeck.matching import Match, Matcher, rank
from tapedeck.spotify import Song

SONG = Song("1", "Cut To The Feeling", ("Carly Rae Jepsen",), 208)


def match(title="Cut To The Feeling", by="Carly Rae Jepsen", seconds=208, album=None, url="a"):
    return Match(url, title, by, seconds, album)


def test_the_release_beats_a_video():
    video = match("Carly Rae Jepsen - Cut To The Feeling (Lyrics)", "Lyrics Hub", url="lyrics")
    release = match(album="Cut To The Feeling", url="release")
    best, other = rank(SONG, [video, release])
    assert (best.url, best.fit) == ("release", "sure")
    assert (other.url, other.fit) == ("lyrics", "check")


@pytest.mark.parametrize(
    "wrong",
    [
        match("Cut To The Feeling (Live)"),
        match("Cut To The Feeling (Karaoke Version)"),
        match(seconds=400),
        match("Run Away With Me"),
        match(by="Somebody Else"),
    ],
)
def test_wrong_versions_are_never_picked(wrong):
    assert rank(SONG, [wrong])[0].fit == "poor"


def test_live_songs_need_live_matches():
    song = Song("1", "Hello (Live)", ("Adele",), 200)
    ranked = rank(
        song, [match("Hello", "Adele", 200, url="studio"), match("Hello (Live)", "Adele", 200)]
    )
    assert [m.fit for m in ranked] == ["check", "poor"]


def test_accents_and_extra_wording_dont_matter():
    song = Song("1", "Déjà Vu - Remastered 2011", ("Beyoncé", "JAY-Z"), 240)
    assert rank(song, [match("Deja Vu (feat. JAY-Z)", "Beyonce", 241, "B'Day")])[0].fit == "sure"


def test_answers_are_remembered(monkeypatch):
    asked = []
    matcher = Matcher()
    monkeypatch.setattr(
        matcher, "_youtube_music", lambda song: asked.append(song) or [match(album="Single")]
    )
    assert matcher.usable(SONG, {}) == matcher.usable(SONG, {})
    assert len(asked) == 1
    assert list(matcher.found(["1", "2"])) == ["1"]
