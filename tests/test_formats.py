import pytest
from yt_dlp import YoutubeDL

from tapedeck.formats import AUDIO, VIDEO, Choice, Extras, ytdlp_options

EVERY_CHOICE = [("video", key) for key in VIDEO] + [("audio", key) for key in AUDIO]


@pytest.mark.parametrize(("kind", "fmt"), EVERY_CHOICE)
def test_ytdlp_accepts_the_options(kind, fmt):
    options = ytdlp_options(Choice(kind, fmt), Extras())
    with YoutubeDL({"quiet": True} | options) as ydl:
        ydl.build_format_selector(options["format"])


def test_resolution_comes_before_codec():
    options = ytdlp_options(Choice("video", "mp4", 1080), Extras())
    assert options["format_sort"][0] == "res:1080"
    assert ytdlp_options(Choice("video", "mp4"), Extras())["format_sort"][0] == "res"


def test_audio_bitrate_is_passed_on():
    options = ytdlp_options(Choice("audio", "mp3", 192), Extras())
    assert options["postprocessors"][0]["preferredquality"] == "192"


def test_extras_can_be_turned_off():
    options = ytdlp_options(Choice("audio", "mp3"), Extras(metadata=False, thumbnail=False))
    assert [step["key"] for step in options["postprocessors"]] == ["FFmpegExtractAudio"]
    assert "writethumbnail" not in options


def test_overrides_win():
    options = ytdlp_options(Choice("video", "mkv"), Extras(overrides={"format": "worst"}))
    assert options["format"] == "worst"


def test_unknown_format_is_rejected():
    with pytest.raises(ValueError, match="Unknown format"):
        Choice("audio", "mp4")
