# PyInstaller recipe for a single-file Windows app. Run build.bat to use it.
import sys
from importlib.util import find_spec

import deno
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

# yt-dlp can be updated from inside the app, and a newer version may use parts
# of Python that today's doesn't. So pack the standard library, minus the bulk.
UNWANTED = {
    "antigravity", "ensurepip", "idlelib", "lib2to3", "pydoc_data", "this",
    "tkinter", "turtle", "turtledemo", "venv",
}
PACKAGES = ["concurrent", "email", "html", "http", "importlib", "json", "urllib", "xml"]
library = [name for name in sys.stdlib_module_names if name not in UNWANTED and find_spec(name)]
for package in PACKAGES:
    library += collect_submodules(package)

analysis = Analysis(
    ["tapedeck/__main__.py"],
    pathex=["."],
    datas=[
        ("tapedeck/ui", "tapedeck/ui"),
        ("tapedeck/licenses", "tapedeck/licenses"),
        ("build/ffmpeg/ffmpeg-license.txt", "tapedeck/licenses"),
        *collect_data_files("ytmusicapi"),
        *copy_metadata("yt-dlp"),
    ],
    binaries=[
        (deno.find_deno_bin(), "."),  # yt-dlp needs it for YouTube
        ("build/ffmpeg/ffmpeg.exe", "."),
        ("build/ffmpeg/ffprobe.exe", "."),
    ],
    hiddenimports=library,
    excludes=sorted(UNWANTED),
)

EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="Tapedeck",
    icon="assets/icon.ico",
    console=False,
    upx=False,
)
