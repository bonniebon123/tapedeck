"""Turn dist/Tapedeck into the two files people download: an installer and a zip."""

import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from tapedeck import __version__  # noqa: E402

DIST = ROOT / "dist"
APP = DIST / "Tapedeck"


def make_zip() -> Path:
    path = DIST / f"Tapedeck-{__version__}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(APP.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(DIST))
    return path


def make_installer() -> Path:
    compiler = ROOT / "build" / "inno" / "ISCC.exe"
    script = ROOT / "tools" / "installer.iss"
    subprocess.run([compiler, "/Qp", f"/DVersion={__version__}", script], check=True)
    return DIST / f"Tapedeck-{__version__}-setup.exe"


if __name__ == "__main__":
    with ThreadPoolExecutor() as pool:
        for job in [pool.submit(make_installer), pool.submit(make_zip)]:
            print(f"Made {job.result()}")
