# PyInstaller recipe for a single-file Windows app. Run build.bat to use it.
import deno

analysis = Analysis(
    ["tapedeck/__main__.py"],
    pathex=["."],
    datas=[("tapedeck/ui", "tapedeck/ui")],
    binaries=[(deno.find_deno_bin(), ".")],  # yt-dlp needs it for YouTube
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
