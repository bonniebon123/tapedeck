from pathlib import Path

import pytest

from tapedeck.history import History


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path))
    return tmp_path


def add(history, title, url="https://example.com"):
    choice = {"kind": "audio", "format": "mp3", "quality": 0}
    history.add(url=url, title=title, choice=choice, folder=Path("/m"), files=[Path("/m/a.mp3")])


def test_entries_survive_a_restart_newest_first():
    history = History()
    add(history, "one")
    add(history, "two")
    assert [entry["title"] for entry in History().entries()] == ["two", "one"]


def test_removing_and_clearing(config):
    history = History()
    add(history, "one")
    add(history, "two")
    history.remove(history.entries()[0]["id"])
    assert [entry["title"] for entry in history.entries()] == ["one"]
    history.clear()
    assert History().entries() == []
    assert not (config / "history.json").exists()


def test_last_time_finds_the_link():
    history = History()
    add(history, "one", "https://example.com/1")
    assert history.last_time("https://example.com/1")
    assert history.last_time("https://example.com/2") is None


def test_a_broken_file_doesnt_stop_the_app(config):
    (config / "history.json").write_text("{ oops")
    assert History().entries() == []
