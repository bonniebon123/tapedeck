import hashlib
import io
import sys
import zipfile

import pytest

from tapedeck import updates
from tapedeck.updates import UpdateError


class Response:
    def __init__(self, content=b"", data=None):
        self.content, self._data = content, data

    def json(self):
        return self._data


def wheel(package, source):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{package}/__init__.py", source)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def pypi(tmp_path, monkeypatch):
    """A pretend PyPI with a yt-dlp from the future."""
    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path))
    files = {
        "yt-dlp": wheel("yt_dlp", "FROM = 'update'"),
        "yt-dlp-ejs/9.9": wheel("yt_dlp_ejs", ""),
    }

    def get(url):
        if url in files:
            return Response(files[url])
        name = url.removeprefix("https://pypi.org/pypi/").removesuffix("/json")
        digest = hashlib.sha256(files[name]).hexdigest()
        file = {"filename": "x-py3-none-any.whl", "url": name, "digests": {"sha256": digest}}
        needs = ['yt-dlp-ejs==9.9; extra == "default"']
        return Response(
            data={"info": {"version": "2099.1.2", "requires_dist": needs}, "urls": [file]}
        )

    monkeypatch.setattr(updates, "_get", get)
    return files


@pytest.fixture
def clean_import(monkeypatch):
    saved = {n: m for n, m in sys.modules.items() if n.split(".")[0] in updates.PACKAGES}
    monkeypatch.setattr(sys, "path", list(sys.path))
    for name in saved:
        del sys.modules[name]
    yield
    for name in [n for n in sys.modules if n.split(".")[0] in updates.PACKAGES]:
        del sys.modules[name]
    sys.modules.update(saved)


def test_an_update_is_used_after_a_restart(clean_import):
    assert updates.install() == "2099.1.2"
    assert (updates.folder() / "2099.1.2" / "yt_dlp_ejs").is_dir()
    updates.activate()
    import yt_dlp

    assert yt_dlp.FROM == "update"


def test_a_broken_update_falls_back(pypi, clean_import):
    pypi["yt-dlp"] = wheel("yt_dlp", "import module_that_does_not_exist")
    updates.install()
    updates.activate()
    import yt_dlp

    assert not hasattr(yt_dlp, "FROM")
    assert updates.installed_versions() == []


def test_older_downloads_are_dropped(clean_import):
    (updates.folder() / "2001.1.1").mkdir(parents=True)
    updates.activate()
    assert updates.installed_versions() == []


def test_a_damaged_download_is_refused(monkeypatch):
    real = updates._get

    def damaged(url):
        response = real(url)
        response.content += b"x"
        return response

    monkeypatch.setattr(updates, "_get", damaged)
    with pytest.raises(UpdateError, match="corrupted"):
        updates.install()
    assert updates.installed_versions() == []


def test_versions_compare_as_numbers():
    assert updates.version_key("2026.10.1") > updates.version_key("2026.9.30")
    assert updates.version_key("2026.12.12") == updates.version_key("2026.12.12")


def test_current_version_prefers_a_newer_download(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path))
    monkeypatch.setattr(updates, "bundled_version", lambda: "2026.1.5")
    assert updates.current_version() == "2026.01.05"
    (tmp_path / "yt-dlp" / "2026.02.01").mkdir(parents=True)
    assert updates.current_version() == "2026.02.01"


def test_starting_the_app_asks_for_the_latest_version_once_a_day(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPEDECK_HOME", str(tmp_path))
    asked = []
    monkeypatch.setattr(
        updates, "_pypi", lambda name: asked.append(name) or {"info": {"version": "2026.03.01"}}
    )
    for _ in range(3):
        assert updates.latest_version(at_most_daily=True) == "2026.03.01"
    assert len(asked) == 1
    updates.latest_version()
    assert len(asked) == 2
