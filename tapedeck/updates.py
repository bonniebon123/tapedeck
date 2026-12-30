"""Keeping yt-dlp current without rebuilding or reinstalling the app.

Newer versions are unpacked into the config folder and loaded from there after
the next start. If one doesn't load, the version that came with the app is used.

This runs before yt-dlp is imported, so nothing here may import it.
"""

import contextlib
import hashlib
import importlib
import io
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from importlib import metadata
from pathlib import Path

log = logging.getLogger(__name__)

PACKAGES = ("yt_dlp", "yt_dlp_ejs")
DAY = 24 * 60 * 60


class UpdateError(Exception):
    """The update didn't work. The message is shown to the user."""


def folder() -> Path:
    # Same place as settings.config_dir, which can't be imported this early.
    return Path(os.environ.get("TAPEDECK_HOME") or Path.home() / ".tapedeck") / "yt-dlp"


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version))


def bundled_version() -> str:
    try:
        return metadata.version("yt-dlp")
    except metadata.PackageNotFoundError:
        return "0"


def current_version() -> str:
    """The version in use, or about to be. Works without loading it."""
    newest = max(
        [bundled_version(), *(path.name for path in installed_versions())], key=version_key
    )
    return ".".join(part.zfill(2) for part in newest.split("."))  # as yt-dlp writes it


def installed_versions() -> list[Path]:
    """Downloaded versions, newest first."""
    if not folder().is_dir():
        return []
    found = [path for path in folder().iterdir() if re.fullmatch(r"\d[\d.]*", path.name)]
    return sorted(found, key=lambda path: version_key(path.name), reverse=True)


def activate() -> None:
    """Load the newest downloaded yt-dlp, if it beats the one that came with the app."""
    for path in installed_versions():
        if version_key(path.name) <= version_key(bundled_version()):
            shutil.rmtree(path, ignore_errors=True)  # the app has caught up
            continue
        sys.path.insert(0, str(path))
        importlib.invalidate_caches()
        try:
            importlib.import_module("yt_dlp")
            return
        except Exception:
            log.exception("yt-dlp %s doesn't work here", path.name)
            sys.path.remove(str(path))
            for name in list(sys.modules):
                if name.split(".")[0] in PACKAGES:
                    del sys.modules[name]
            shutil.rmtree(path, ignore_errors=True)


def latest_version(at_most_daily: bool = False) -> str:
    note = folder() / "latest.txt"
    if at_most_daily:
        with contextlib.suppress(OSError):
            if 0 <= time.time() - note.stat().st_mtime < DAY:
                return note.read_text("utf-8")
    version = _pypi("yt-dlp")["info"]["version"]
    with contextlib.suppress(OSError):
        folder().mkdir(parents=True, exist_ok=True)
        note.write_text(version, "utf-8")
    return version


def install() -> str:
    """Download the latest yt-dlp for the next start. Returns its version."""
    release = _pypi("yt-dlp")
    version = release["info"]["version"]
    target = folder() / version
    if target.exists():
        return version

    wheels = [_wheel(release)]
    # yt-dlp's YouTube scripts are a separate package that has to match exactly.
    for requirement in release["info"].get("requires_dist") or []:
        if match := re.match(r"yt-dlp-ejs==([\w.]+)", requirement):
            wheels.append(_wheel(_pypi("yt-dlp-ejs", match[1])))
            break

    try:
        folder().mkdir(parents=True, exist_ok=True)
        draft = Path(tempfile.mkdtemp(prefix="new-", dir=folder()))
        try:
            for wheel in wheels:
                with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
                    archive.extractall(draft)
            draft.rename(target)
        finally:
            shutil.rmtree(draft, ignore_errors=True)
    except OSError as error:
        raise UpdateError(f"Couldn't save the update: {error.strerror or error}") from error
    return version


def restart() -> None:
    """Start a second copy of the app. The caller closes this one."""
    frozen = getattr(sys, "frozen", False)
    command = [sys.executable] if frozen else [sys.executable, "-m", "tapedeck"]
    # Without this, a single-file app would reuse the files this copy is about to delete.
    subprocess.Popen(
        command, env=os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1", "TAPEDECK_RESTART": "1"}
    )


def _pypi(package: str, version: str = "") -> dict:
    path = f"{package}/{version}" if version else package
    return _get(f"https://pypi.org/pypi/{path}/json").json()


def _wheel(release: dict) -> bytes:
    file = next((f for f in release["urls"] if f["filename"].endswith("-none-any.whl")), None)
    if file is None:
        raise UpdateError("That version can't be installed here")
    content = _get(file["url"]).content
    if hashlib.sha256(content).hexdigest() != file["digests"]["sha256"]:
        raise UpdateError("The download got corrupted, try again")
    return content


def _get(url: str):
    import requests

    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
    except requests.RequestException as error:
        raise UpdateError("Couldn't check for updates") from error
    return response
