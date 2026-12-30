"""Download what build.bat needs: ffmpeg into build/ffmpeg, and Inno Setup into build/inno.

To move to a newer release, change the link and the sha256. The ffmpeg one is listed on
https://github.com/GyanD/codexffmpeg/releases. Then update tapedeck/licenses.
"""

import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import requests

BUILD = Path(__file__).parent.parent / "build"

FFMPEG = "ffmpeg-9.1-essentials_build"
FFMPEG_URL = f"https://github.com/GyanD/codexffmpeg/releases/download/9.1/{FFMPEG}.zip"
FFMPEG_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"

INNO_URL = (
    "https://api.nuget.org/v3-flatcontainer/tools.innosetup/7.1.1/tools.innosetup.7.1.1.nupkg"
)
INNO_SHA256 = "116cc1548c861f2f9bb9aef9b3017ed834e49804b6435853a8b6ba2e8f76ba67"


def fetch(name: str, url: str, sha256: str, pick) -> None:
    """Unpack a zip file into build/name. `pick` gives each file's new name, or None to skip it."""
    folder = BUILD / name
    stamp = folder / "sha256.txt"
    if stamp.is_file() and stamp.read_text() == sha256:
        return

    print(f"Downloading {name}")
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.TemporaryFile() as file:
        with requests.get(url, stream=True, timeout=60) as response:
            response.raise_for_status()
            for chunk in response.iter_content(1 << 20):
                digest.update(chunk)
                file.write(chunk)
        if digest.hexdigest() != sha256:
            sys.exit(f"The {name} download doesn't have the expected contents.")
        with zipfile.ZipFile(file) as archive:
            for inside in archive.namelist():
                if new_name := pick(inside):
                    target = folder / new_name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(inside) as source, open(target, "wb") as copy:
                        shutil.copyfileobj(source, copy)
    stamp.write_text(sha256)


def main() -> None:
    wanted = {
        f"{FFMPEG}/bin/ffmpeg.exe": "ffmpeg.exe",
        f"{FFMPEG}/bin/ffprobe.exe": "ffprobe.exe",
        f"{FFMPEG}/LICENSE": "ffmpeg-license.txt",
    }
    fetch("ffmpeg", FFMPEG_URL, FFMPEG_SHA256, wanted.get)
    fetch(
        "inno",
        INNO_URL,
        INNO_SHA256,
        lambda name: name.removeprefix("tools/") if name.startswith("tools/") else None,
    )


if __name__ == "__main__":
    main()
