"""Settings, stored as plain JSON that is safe to edit by hand."""

import contextlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath

from tapedeck.formats import AUDIO, VIDEO, Choice
from tapedeck.places import Place

# Browsers whose sign-ins yt-dlp can borrow for posts that need an account.
BROWSERS = ("firefox", "chrome", "edge", "brave", "safari")

DEFAULT_FILENAME = "%(title).150B.%(ext)s"


def config_dir() -> Path:
    return Path(os.environ.get("TAPEDECK_HOME") or Path.home() / ".tapedeck")


def default_places() -> list[Place]:
    return [Place("Downloads", str(Path.home() / "Downloads"))]


@dataclass(frozen=True)
class Preset:
    """A named set of choices for the main form."""

    name: str
    kind: str
    format: str
    quality: int = 0
    place: Place | None = None  # None leaves the current place alone

    @classmethod
    def from_dict(cls, data: dict) -> "Preset":
        choice = Choice(data["kind"], data["format"], int(data.get("quality") or 0))
        place = Place.from_dict(data["place"]) if data.get("place") else None
        name = str(data.get("name") or "").strip() or choice.format.upper()
        return cls(name, choice.kind, choice.format, choice.quality, place)


def read_all(kind: type, items: list | None) -> list:
    """Turn JSON items into places or presets, leaving out the ones that make no sense."""
    result = []
    for item in items or []:
        try:
            result.append(kind.from_dict(item))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return result


@dataclass
class Settings:
    # What was picked last time
    kind: str = "video"
    video_format: str = "mp4"
    video_quality: int = 0
    audio_format: str = "mp3"
    audio_quality: int = 0
    place: int = 0  # index into `places`
    places: list[Place] = field(default_factory=default_places)
    presets: list[Preset] = field(default_factory=list)

    # The app itself. What it looks like is in looks.py.
    notify: bool = True
    tray_on_close: bool = False
    clipboard: bool = False  # offer to download links as they're copied
    volume: int = 80
    old_ui: bool = False  # the plain interface from before looks

    # Downloading
    filename: str = DEFAULT_FILENAME
    embed_metadata: bool = True
    embed_thumbnail: bool = True
    parallel: int = 2
    list_folders: bool = False  # give every playlist and album its own folder
    history: bool = True
    check_updates: bool = True
    sign_in_from: str = ""  # one of BROWSERS; empty never touches a browser
    ytdlp: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        """Build settings from untrusted JSON, falling back per field."""
        settings = cls()
        for name, default in asdict(settings).items():
            if name not in ("places", "presets") and type(data.get(name)) is type(default):
                setattr(settings, name, data[name])

        settings.places = read_all(Place, data.get("places")) or default_places()
        settings.presets = read_all(Preset, data.get("presets"))

        defaults = cls()
        if settings.kind not in ("video", "audio"):
            settings.kind = defaults.kind
        if settings.video_format not in VIDEO:
            settings.video_format = defaults.video_format
        if settings.audio_format not in AUDIO:
            settings.audio_format = defaults.audio_format
        if settings.sign_in_from not in BROWSERS:
            settings.sign_in_from = defaults.sign_in_from
        if filename_problem(settings.filename):
            settings.filename = defaults.filename
        settings.video_quality = max(0, settings.video_quality)
        settings.audio_quality = max(0, settings.audio_quality)
        settings.volume = min(max(0, settings.volume), 100)
        settings.parallel = min(max(1, settings.parallel), 8)
        settings.place = min(max(0, settings.place), len(settings.places) - 1)
        return settings

    def ytdlp_options(self) -> dict:
        """Options that apply to every request, with the user's own ones on top."""
        sign_in = {"cookiesfrombrowser": (self.sign_in_from,)} if self.sign_in_from else {}
        return sign_in | self.ytdlp

    def to_dict(self) -> dict:
        return asdict(self)


def filename_problem(template: str) -> str | None:
    """Explain what's wrong with a filename template, or return None."""
    if not template.strip():
        return "File name can't be empty"
    if "%(ext)s" not in template:
        return "File name needs %(ext)s in it"
    for path in (PureWindowsPath(template), PurePosixPath(template)):
        if path.anchor or ".." in path.parts:
            return "File name can't point outside the folder"
    return None


def template_problem(template: str) -> str | None:
    """What yt-dlp itself has against a filename template. Loads yt-dlp."""
    from yt_dlp import YoutubeDL

    if error := YoutubeDL.validate_outtmpl(template):
        return f"That file name won't work: {error}"
    return None


def load() -> Settings:
    path = config_dir() / "settings.json"
    try:
        data = json.loads(path.read_text("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError):
        # Keep the unreadable file around so a typo doesn't cost anyone their setup.
        with contextlib.suppress(OSError):
            path.replace(path.with_name("settings.broken.json"))
        return Settings()
    return Settings.from_dict(data)


def save(settings: Settings) -> None:
    folder = config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    draft = folder / "settings.json.tmp"
    draft.write_text(json.dumps(settings.to_dict(), indent=2, ensure_ascii=False), "utf-8")
    draft.replace(folder / "settings.json")
