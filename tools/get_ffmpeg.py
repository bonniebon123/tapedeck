"""Download the ffmpeg that goes into Tapedeck.exe, into build/ffmpeg.

To move to a newer release, change VERSION and copy the sha256 from
https://github.com/GyanD/codexffmpeg/releases, then update tapedeck/licenses.
"""

import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import requests

VERSION = "9.1"
SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"

NAME = f"ffmpeg-{VERSION}-essentials_build"
URL = f"https://github.com/GyanD/codexffmpeg/releases/download/{VERSION}/{NAME}.zip"
WANTED = {
    f"{NAME}/bin/ffmpeg.exe": "ffmpeg.exe",
    f"{NAME}/bin/ffprobe.exe": "ffprobe.exe",
    f"{NAME}/LICENSE": "ffmpeg-license.txt",
}

FOLDER = Path(__file__).parent.parent / "build" / "ffmpeg"


def main() -> None:
    stamp = FOLDER / "sha256.txt"
    if stamp.is_file() and stamp.read_text() == SHA256:
        return

    print(f"Downloading ffmpeg {VERSION}")
    FOLDER.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.TemporaryFile() as file:
        with requests.get(URL, stream=True, timeout=60) as response:
            response.raise_for_status()
            for chunk in response.iter_content(1 << 20):
                digest.update(chunk)
                file.write(chunk)
        if digest.hexdigest() != SHA256:
            sys.exit("The ffmpeg download doesn't have the expected contents.")
        with zipfile.ZipFile(file) as archive:
            for inside, name in WANTED.items():
                with archive.open(inside) as source, open(FOLDER / name, "wb") as target:
                    shutil.copyfileobj(source, target)
    stamp.write_text(SHA256)


if __name__ == "__main__":
    main()
