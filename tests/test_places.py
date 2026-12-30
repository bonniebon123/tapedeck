import os
import time

import pytest

from tapedeck.places import Place, PlaceError


def make_folder(path, modified):
    path.mkdir()
    os.utime(path, (modified, modified))
    return path


def test_plain_folder_resolves_to_itself(tmp_path):
    assert Place("Here", str(tmp_path)).resolve() == tmp_path


def test_newest_picks_the_last_modified_subfolder(tmp_path):
    make_folder(tmp_path / "a", 1_000)
    newest = make_folder(tmp_path / "b", 3_000)
    make_folder(tmp_path / "c", 2_000)
    assert Place("Newest", str(tmp_path), newest=True).resolve() == newest


def test_newest_is_looked_up_every_time(tmp_path):
    first = make_folder(tmp_path / "first", 1_000)
    place = Place("Newest", str(tmp_path), newest=True)
    assert place.resolve() == first
    second = make_folder(tmp_path / "second", 2_000)
    assert place.resolve() == second


def test_newest_ignores_files_and_hidden_folders(tmp_path):
    folder = make_folder(tmp_path / "project", 1_000)
    make_folder(tmp_path / ".tapedeck-work", 5_000)
    (tmp_path / "notes.txt").write_text("newer than the folder")
    assert Place("Newest", str(tmp_path), newest=True).resolve() == folder


@pytest.mark.skipif(os.name != "nt", reason="creation time isn't reliable elsewhere")
def test_newest_by_creation_time(tmp_path):
    make_folder(tmp_path / "old", 9_000_000_000)
    os.utime(tmp_path / "old", (9_000_000_000, 9_000_000_000))
    time.sleep(0.05)
    created_last = make_folder(tmp_path / "new", 1_000)
    place = Place("Newest", str(tmp_path), newest=True, sort_by="created")
    assert place.resolve() == created_last


def test_problems_are_explained(tmp_path):
    with pytest.raises(PlaceError, match="no folders"):
        Place("Newest", str(tmp_path), newest=True).resolve()
    with pytest.raises(PlaceError, match="doesn't exist"):
        Place("Gone", str(tmp_path / "gone")).resolve()
