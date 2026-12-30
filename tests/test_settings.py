import json

import pytest

from tapedeck import settings
from tapedeck.places import Place
from tapedeck.settings import DEFAULT_FILENAME, Preset, Settings, filename_problem


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path))
    return tmp_path


def test_first_run_uses_defaults():
    assert settings.load() == Settings()


def test_settings_survive_a_round_trip():
    saved = Settings(
        kind="audio",
        audio_format="flac",
        accent="#336699",
        places=[Place("Music", "/music"), Place("Latest", "/projects", newest=True)],
        place=1,
        presets=[Preset("Songs", "audio", "mp3", 320, Place("Music", "/music"))],
        ytdlp={"ratelimit": 500_000},
    )
    settings.save(saved)
    assert settings.load() == saved


def test_bad_values_fall_back_one_by_one():
    loaded = Settings.from_dict(
        {
            "kind": "hologram",
            "video_format": "mkv",
            "parallel": 500,
            "accent": "red; }",
            "embed_metadata": "yes",
            "places": [{"name": "No path"}, "nonsense", {"path": "/ok"}],
            "place": 7,
        }
    )
    assert loaded.kind == "video"
    assert loaded.video_format == "mkv"
    assert loaded.parallel == 8
    assert loaded.accent == ""
    assert loaded.embed_metadata is True
    assert loaded.places == [Place("ok", "/ok")]
    assert loaded.place == 0


def test_broken_file_is_kept(config):
    (config / "settings.json").write_text("{ oops")
    assert settings.load() == Settings()
    assert (config / "settings.broken.json").read_text() == "{ oops"


def test_saved_file_is_plain_json(config):
    settings.save(Settings())
    assert json.loads((config / "settings.json").read_text("utf-8"))["filename"] == DEFAULT_FILENAME


@pytest.mark.parametrize(
    "template",
    ["", "%(title)s", "../%(title)s.%(ext)s", "C:\\%(title)s.%(ext)s", "/tmp/%(title)s.%(ext)s"],
)
def test_filename_templates_that_are_refused(template):
    assert filename_problem(template)


@pytest.mark.parametrize("template", [DEFAULT_FILENAME, "%(channel)s/%(title)s.%(ext)s"])
def test_filename_templates_that_work(template):
    assert filename_problem(template) is None


def test_browser_sign_in_is_opt_in():
    assert Settings().ytdlp_options() == {}
    assert Settings.from_dict({"sign_in_from": "netscape"}).ytdlp_options() == {}
    chosen = Settings.from_dict({"sign_in_from": "firefox", "ytdlp": {"ratelimit": 5}})
    assert chosen.ytdlp_options() == {"cookiesfrombrowser": ("firefox",), "ratelimit": 5}


def test_presets_that_make_no_sense_are_dropped():
    good = {"name": "Phone", "kind": "video", "format": "mp4", "quality": 720}
    bad = {"name": "Odd", "kind": "audio", "format": "mp4"}
    assert Settings.from_dict({"presets": [good, bad]}).presets == [
        Preset("Phone", "video", "mp4", 720)
    ]
