import pytest
import requests

from tapedeck.media import MediaServer, kind_of, read_range


@pytest.fixture
def link(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(bytes(range(100)))
    server = MediaServer()
    yield server.link(path)
    server.shut_down()


def test_files_are_served_whole_and_in_parts(link):
    assert requests.get(link).content == bytes(range(100))
    part = requests.get(link, headers={"Range": "bytes=10-19"})
    assert (part.status_code, part.content) == (206, bytes(range(10, 20)))
    assert part.headers["Content-Range"] == "bytes 10-19/100"
    assert requests.get(link, headers={"Range": "bytes=500-"}).status_code == 416


def test_only_known_links_work(link):
    base, secret, key = link.rsplit("/", 2)
    for wrong in (f"{base}/nope/{key}", f"{base}/{secret}/nope", f"{base}/{secret}/../{key}", base):
        assert requests.get(wrong).status_code == 404


def test_ranges():
    assert read_range(None, 10) == (0, 10)
    assert read_range("bytes=4-", 10) == (4, 10)
    assert read_range("bytes=-3", 10) == (7, 10)
    assert read_range("bytes=2-99", 10) == (2, 10)
    assert read_range("bytes=10-", 10) is None


def test_kinds(tmp_path):
    assert [kind_of(tmp_path / n) for n in ("a.MP3", "a.webm", "a.txt")] == ["audio", "video", ""]
