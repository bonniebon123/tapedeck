# PyInstaller recipe for the Windows app, a folder with Tapedeck.exe in it. Run build.bat to use it.
import sys
from importlib.util import find_spec

import deno
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

sys.path.insert(0, SPECPATH)
from tapedeck import __version__

numbers = (*map(int, __version__.split(".")), 0)
about = {
    "FileDescription": "Tapedeck",  # Windows shows this name in the task manager and notifications
    "FileVersion": __version__,
    "ProductName": "Tapedeck",
    "ProductVersion": __version__,
}
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        StringFileInfo([StringTable("040904B0", [StringStruct(*pair) for pair in about.items()])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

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
        ("tapedeck/icon.ico", "tapedeck"),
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

exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="Tapedeck",
    icon="tapedeck/icon.ico",
    version=version,
    console=False,
    upx=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name="Tapedeck", upx=False)
