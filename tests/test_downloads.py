import threading
import time
from pathlib import Path

import pytest

from tapedeck import downloads, youtube
from tapedeck.downloads import DownloadQueue, free_name, readable_error, resolutions
from tapedeck.formats import Choice, Extras


class FakeYoutubeDL:
    """Stands in for yt-dlp: writes one file, or fails, depending on the link."""

    waiting = threading.Event()

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def add_post_processor(self, *_, **__):
        pass

    def prepare_filename(self, info):
        return f"{info['title']}.{info['ext']}"

    def download(self, urls):
        if "broken" in urls[0]:
            self.options["logger"].error("ERROR: [youtube] abc123: Video unavailable")
            return 1
        path = Path(self.options["paths"]["home"]) / "clip.mp4"
        path.parent.mkdir(exist_ok=True)  # as yt-dlp does
        path.write_text("new")
        report = {"status": "downloading", "info_dict": {}, "downloaded_bytes": 1, "total_bytes": 2}
        self.options["progress_hooks"][0](report)
        while "endless" in urls[0]:
            self.waiting.set()
            time.sleep(0.01)
            self.options["progress_hooks"][0](report)
        self.options["post_hooks"][0](str(path))
        if "pair" in urls[0]:
            path.write_text("second")
            self.options["post_hooks"][0](str(path))
        return 0


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "YoutubeDL", FakeYoutubeDL)
    queue = DownloadQueue()

    def add(url, **more):
        return queue, queue.add(
            url=url,
            title="Clip",
            folder=tmp_path,
            choice=Choice("video", "mp4"),
            filename="%(title)s.%(ext)s",
            extras=Extras(),
            **more,
        )

    yield add
    queue.shut_down()


def wait_for(download):
    deadline = time.time() + 5
    while download.active and time.time() < deadline:
        time.sleep(0.01)


def test_existing_files_are_never_replaced(run, tmp_path):
    (tmp_path / "clip.mp4").write_text("old")
    _, download = run("https://example.com/ok")
    wait_for(download)
    assert download.state == "done"
    assert (tmp_path / "clip.mp4").read_text() == "old"
    assert (tmp_path / "clip (2).mp4").read_text() == "new"


def test_items_with_the_same_title_are_all_kept(run, tmp_path):
    _, download = run("https://example.com/pair")
    wait_for(download)
    assert [path.name for path in download.files] == ["clip.mp4", "clip (2).mp4"]
    assert (tmp_path / "clip (2).mp4").read_text() == "second"


@pytest.fixture
def playlist(monkeypatch):
    videos = [
        {"url": f"https://example.com/{name}", "title": name} for name in ("one", "broken", "three")
    ]
    monkeypatch.setattr(youtube, "is_list", lambda url: "list" in url)
    monkeypatch.setattr(youtube, "read_list", lambda url, options: ("My: list", videos))
    return videos


def test_playlist_reports_what_is_missing_and_retries_only_that(run, tmp_path, playlist):
    queue, download = run("https://example.com/list")
    wait_for(download)
    assert download.state == "done"
    assert download.stage == "Saved 2 of 3, 1 couldn't be saved"
    assert download.missed() == ["broken: Video unavailable"]

    download.items[1].url = "https://example.com/fixed"
    queue.retry(download.id)
    wait_for(download)
    assert download.stage == "Saved 1 of 1"
    assert download.missed() == []
    assert len(list(tmp_path.iterdir())) == 3


def test_playlist_skips_what_is_already_there(run, tmp_path, playlist):
    (tmp_path / "one.mp4").write_text("old")
    _, download = run("https://example.com/list")
    wait_for(download)
    assert download.stage == "Saved 1 of 3, 1 already there, 1 couldn't be saved"
    assert (tmp_path / "one.mp4").read_text() == "old"


def test_playlist_can_get_its_own_folder(run, tmp_path, playlist):
    _, download = run("https://example.com/list", own_folder=True)
    wait_for(download)
    assert download.folder.parent == tmp_path
    assert len(list(download.folder.iterdir())) == 2


def test_failed_downloads_can_be_retried(run, tmp_path):
    queue, download = run("https://example.com/broken")
    wait_for(download)
    download.items[0].url = "https://example.com/ok"
    queue.retry(download.id)
    wait_for(download)
    assert (download.state, download.stage) == ("done", "Saved")


def test_failure_is_explained_and_cleaned_up(run, tmp_path):
    _, download = run("https://example.com/broken")
    wait_for(download)
    assert (download.state, download.stage) == ("failed", "Video unavailable")
    assert list(tmp_path.iterdir()) == []


def test_cancelling_leaves_nothing_behind(run, tmp_path):
    FakeYoutubeDL.waiting.clear()
    queue, download = run("https://example.com/endless")
    assert FakeYoutubeDL.waiting.wait(5)
    queue.cancel(download.id)
    wait_for(download)
    assert download.state == "cancelled"
    assert list(tmp_path.iterdir()) == []


def test_free_name_counts_up(tmp_path):
    for name in ("a.mp3", "a (2).mp3"):
        (tmp_path / name).touch()
    assert free_name(tmp_path / "a.mp3").name == "a (3).mp3"
    assert free_name(tmp_path / "b.mp3").name == "b.mp3"


def test_errors_lose_their_prefixes():
    raw = "\x1b[0;31mERROR:\x1b[0m [youtube] dQw4: Private video; please report this issue on"
    assert readable_error(raw) == "Private video"
    assert readable_error("") == "The download failed."


def test_sign_in_errors_point_to_the_setting():
    raw = "ERROR: [Instagram] abc: login required. Use --cookies-from-browser or --cookies for it"
    assert readable_error(raw) == (
        "login required. Try choosing your browser under Settings, Sign-in."
    )


def test_resolutions_handle_portrait_and_audio():
    formats = [
        {"width": 1920, "height": 1080, "vcodec": "avc1"},
        {"width": 1080, "height": 1920, "vcodec": "vp9"},
        {"width": 1280, "height": 720, "vcodec": "avc1"},
        {"height": None, "vcodec": "none"},
    ]
    assert resolutions(formats) == [1080, 720]
