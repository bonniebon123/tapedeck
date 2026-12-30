"""How the window looks: colours, background, wording and where things are.

A look is a flat dict of the values in FIELDS plus "layout", "hidden" and "texts".
Looks can come from other people's files, so everything goes through `clean`.
"""

import contextlib
import hashlib
import json
import logging
import re
import shutil
import threading
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from tapedeck.settings import config_dir

log = logging.getLogger(__name__)

IMAGES = ("png", "jpg", "jpeg", "webp", "avif", "bmp", "gif")
VIDEOS = ("mp4", "webm", "mov", "m4v")
BACKGROUND_NAME = re.compile(r"[0-9a-f]{20}\.(" + "|".join(IMAGES + VIDEOS) + ")")
LARGEST_BACKGROUND = 500 * 1024 * 1024
LOOK_FILE = ".tapedecktheme"


class LookError(Exception):
    """Something is wrong with a look or a background. The message is shown to the user."""


@dataclass(frozen=True)
class Colour:
    default: str

    def accepts(self, value) -> bool:
        return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value))


@dataclass(frozen=True)
class Range:
    default: int
    least: int
    most: int

    def accepts(self, value) -> bool:
        return type(value) is int and self.least <= value <= self.most


@dataclass(frozen=True)
class Pick:
    default: str
    options: tuple[str, ...]

    def accepts(self, value) -> bool:
        return isinstance(value, str) and value in self.options


@dataclass(frozen=True)
class Flag:
    default: bool

    def accepts(self, value) -> bool:
        return isinstance(value, bool)


@dataclass(frozen=True)
class Font:
    default: str

    def accepts(self, value) -> bool:
        return isinstance(value, str) and bool(re.fullmatch(r"[\w .&'()+-]{1,64}", value))


FIELDS = {
    # Colours
    "accent": Colour("#f0b90b"),
    "text": Colour("#ececec"),
    "muted": Colour("#9a9a9a"),
    # Behind everything
    "background": Colour("#1a1a1a"),
    "background_end": Colour("#1a1a1a"),
    "background_angle": Range(180, 0, 360),
    "image_fit": Pick("cover", ("cover", "contain", "tile")),
    "image_zoom": Range(100, 100, 300),
    "image_x": Range(50, 0, 100),
    "image_y": Range(50, 0, 100),
    "image_blur": Range(0, 0, 40),
    "image_dim": Range(35, 0, 90),
    "motion": Flag(True),
    "motion_always": Flag(False),  # also while another program is in use
    # Panels
    "panel": Colour("#252525"),
    "panel_opacity": Range(85, 0, 100),
    "panel_blur": Range(8, 0, 40),
    "panel_border": Colour("#3c3c3c"),
    "panel_border_width": Range(0, 0, 4),
    "panel_corner": Range(10, 0, 32),
    "panel_shadow": Range(0, 0, 100),
    "panel_glow": Range(0, 0, 30),
    # Buttons and boxes
    "control": Colour("#333333"),
    "control_corner": Range(6, 0, 24),
    "control_height": Range(34, 28, 48),
    # The window itself
    "window_border": Colour("#3c3c3c"),
    "window_border_width": Range(1, 0, 8),
    "window_corner": Range(10, 0, 40),
    "window_opacity": Range(100, 40, 100),
    # Text and spacing
    "font": Font("Segoe UI"),
    "heading_font": Font("Segoe UI"),
    "heading_size": Range(24, 14, 56),
    "heading_weight": Range(600, 300, 900),
    "text_size": Range(14, 11, 20),
    "caps": Flag(False),
    "gap": Range(12, 4, 28),
    "tabs_place": Pick("top", ("top", "left", "bottom")),
    "tabs_style": Pick("auto", ("auto", "icons", "text", "both")),
    "animations": Flag(True),
}

# What can be moved around. Things only fit in zones of their own kind.
ZONES = {
    "tabs": ("tab", ["tab-download", "tab-search", "tab-presets", "tab-history", "tab-customize"]),
    "main": ("panel", ["heading", "link", "options", "action"]),
    "side": ("panel", ["downloads", "stats", "recent"]),
    "options": ("row", ["kind", "format", "quality", "place"]),
    "titlebar-left": ("button", []),
    "titlebar-right": ("button", ["settings", "mini", "pin", "minimize", "maximize", "close"]),
    "link-buttons": ("button", ["paste"]),
    "action-buttons": ("button", ["start"]),
    "footer": ("button", ["open-folder"]),
}
# Without these there would be no way back.
# There for people who want them, in the layout editor.
HIDDEN_AT_FIRST = ("heading", "stats")
ALWAYS_SHOWN = ("close", "tab-download", "tab-customize")

# Ready-made looks. They leave the user's layout and wording alone.
READY_MADE = {
    "Default": {},
    "Light": {
        "accent": "#2f6fde",
        "text": "#1f1f1f",
        "muted": "#666666",
        "background": "#f0f0f0",
        "background_end": "#f0f0f0",
        "panel": "#ffffff",
        "panel_border": "#d0d0d0",
        "control": "#f4f4f4",
        "window_border": "#b8b8b8",
    },
    "Purple": {
        "accent": "#a472ff",
        "text": "#f5f3fa",
        "muted": "#a5a2b8",
        "background": "#1c1b26",
        "background_end": "#33284a",
        "background_angle": 155,
        "panel": "#2a2838",
        "panel_opacity": 72,
        "panel_border": "#454159",
        "panel_border_width": 1,
        "panel_corner": 14,
        "control": "#201e2c",
        "window_border": "#5b5475",
        "window_corner": 16,
    },
    "Sunset": {
        "accent": "#ff8f70",
        "muted": "#c9b3d1",
        "background": "#2b1b4d",
        "background_end": "#b0527e",
        "background_angle": 170,
        "panel": "#1d1430",
        "panel_opacity": 62,
        "panel_corner": 20,
        "control": "#2a1c42",
        "control_corner": 14,
        "window_border": "#c26d92",
        "window_corner": 16,
    },
    "Green": {
        "accent": "#b6d867",
        "muted": "#9db3a3",
        "background": "#17221b",
        "background_end": "#17221b",
        "panel": "#203026",
        "control": "#2b3f33",
        "window_border": "#46604d",
    },
    "Hacker": {
        "accent": "#4df08a",
        "text": "#c9f7d9",
        "muted": "#6f9c80",
        "background": "#050806",
        "background_end": "#050806",
        "panel": "#0a100c",
        "panel_border": "#23462f",
        "panel_border_width": 1,
        "panel_corner": 0,
        "control": "#070c09",
        "control_corner": 0,
        "window_border": "#2f6b43",
        "window_corner": 0,
        "font": "Consolas",
        "heading_font": "Consolas",
    },
}

# The interface from before looks. The page draws it in place of the user's look.
OLD_UI = {
    "accent": "#f0b90b",
    "panel_opacity": 0,
    "panel_blur": 0,
    "panel_border_width": 0,
    "panel_shadow": 0,
    "panel_corner": 6,
    "control_corner": 4,
    "control_height": 34,
    "window_border_width": 0,
    "font": "Segoe UI",
    "heading_font": "Segoe UI",
    "caps": False,
    "gap": 16,
    "tabs_style": "text",
    "animations": False,
}
OLD_UI_DARK = {
    "text": "#eceeec",
    "muted": "#9da39f",
    "background": "#1b1d1c",
    "background_end": "#1b1d1c",
    "panel": "#1b1d1c",
    "panel_border": "#3b403d",
    "control": "#262928",
}
OLD_UI_LIGHT = {
    "text": "#1a1c1b",
    "muted": "#5d6360",
    "background": "#f1f2f0",
    "background_end": "#f1f2f0",
    "panel": "#f1f2f0",
    "panel_border": "#cfd3d0",
    "control": "#ffffff",
}
OLD_UI_HIDES = [
    *("tab-customize", "heading", "stats", "recent", "paste", "open-folder"),
    *("mini", "pin", "minimize", "maximize", "close"),
]


def clean(data: dict) -> dict:
    """A complete look from untrusted JSON. Anything that makes no sense gets the default."""
    if not isinstance(data, dict):
        data = {}
    look = {}
    for name, field in FIELDS.items():
        value = data.get(name)
        look[name] = value if field.accepts(value) else field.default
    image = data.get("image")
    known = isinstance(image, str) and BACKGROUND_NAME.fullmatch(image)
    look["image"] = image if known else ""
    look["layout"] = clean_layout(data.get("layout"))
    movable = {item for _, items in ZONES.values() for item in items}
    hidden = data.get("hidden")
    if not isinstance(hidden, list):
        hidden = HIDDEN_AT_FIRST
    look["hidden"] = sorted(
        {i for i in hidden if isinstance(i, str) and i in movable and i not in ALWAYS_SHOWN}
    )
    texts = data.get("texts") if isinstance(data.get("texts"), dict) else {}
    look["texts"] = {
        key: value[:200]
        for key, value in list(texts.items())[:300]
        if re.fullmatch(r"[a-z0-9-]{1,40}", str(key)) and isinstance(value, str)
    }
    return look


def clean_layout(data) -> dict[str, list[str]]:
    """Every item exactly once, in a zone of its kind. Lost items go back where they started."""
    data = data if isinstance(data, dict) else {}
    kinds = {item: kind for kind, items in ZONES.values() for item in items}
    layout, placed = {}, set()
    for zone, (kind, _) in ZONES.items():
        items = data.get(zone)
        layout[zone] = []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, str) and kinds.get(item) == kind and item not in placed:
                layout[zone].append(item)
                placed.add(item)
    for zone, (_, items) in ZONES.items():
        for position, item in enumerate(items):
            if item not in placed:
                layout[zone].insert(position, item)
    return layout


def describe_fields() -> dict:
    """The defaults and limits, for the page to build its controls from."""
    return {
        "fields": {name: asdict(field) for name, field in FIELDS.items()},
        "zones": {zone: {"kind": kind, "items": items} for zone, (kind, items) in ZONES.items()},
        "always_shown": ALWAYS_SHOWN,
        "defaults": clean({}),
        "old_ui": {
            name: clean(OLD_UI | colours) | {"hidden": OLD_UI_HIDES}
            for name, colours in (("dark", OLD_UI_DARK), ("light", OLD_UI_LIGHT))
        },
        "ready_made": [{"name": name, "look": look} for name, look in READY_MADE.items()],
        "images": IMAGES,
        "videos": VIDEOS,
    }


class Looks:
    """The look in use and the saved ones, in looks.json, with their backgrounds beside it."""

    def __init__(self, first: Callable[[], dict] = dict):
        self._lock = threading.RLock()
        self._path = config_dir() / "looks.json"
        self._backgrounds = config_dir() / "backgrounds"
        self.current, self.saved = clean(first()), []
        if not self._path.exists() and self.current != clean({}):
            self._save()  # the old settings it came from are about to go
        self._load()
        self._tidy()

    def use(self, look: dict) -> None:
        with self._lock:
            self.current = clean(look)
            self._save()

    def save_as(self, name: str, look: dict) -> list[dict]:
        name = " ".join(name.split())[:60]
        if not name:
            raise LookError("Give it a name first")
        with self._lock:
            entry = {"name": name, "look": clean(look)}
            names = [other["name"].casefold() for other in self.saved]
            if name.casefold() in names:
                self.saved[names.index(name.casefold())] = entry
            else:
                self.saved.append(entry)
            self._save()
            return self.saved

    def remove(self, name: str) -> list[dict]:
        with self._lock:
            self.saved = [entry for entry in self.saved if entry["name"] != name]
            self._save()
            return self.saved

    # Backgrounds are copied in, so moving or deleting the original does no harm.

    def add_background(self, source: Path) -> str:
        extension = source.suffix.lower().lstrip(".")
        if extension not in IMAGES + VIDEOS:
            raise LookError("That file type doesn't work. Use an image, GIF, MP4, WebM or MOV")
        try:
            if source.stat().st_size > LARGEST_BACKGROUND:
                raise LookError("That file is too big (500 MB max)")
            with source.open("rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest()[:20]
            name = f"{digest}.{extension}"
            target = self._backgrounds / name
            if not target.exists():
                self._backgrounds.mkdir(parents=True, exist_ok=True)
                draft = target.with_name(target.name + ".tmp")
                shutil.copyfile(source, draft)
                draft.replace(target)
        except OSError as error:
            raise LookError(f"Couldn't use that file: {error.strerror or error}") from error
        return name

    def background(self, name: str) -> Path | None:
        path = self._backgrounds / name
        return path if BACKGROUND_NAME.fullmatch(name) and path.is_file() else None

    # Sharing

    def export(self, name: str, look: dict, target: Path) -> None:
        look = clean(look)
        picture = self.background(look["image"])
        try:
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("look.json", json.dumps({"name": name, "look": look}, indent=1))
                if picture:
                    archive.write(picture, picture.name, zipfile.ZIP_STORED)
        except OSError as error:
            raise LookError(f"Couldn't save the theme: {error.strerror or error}") from error

    def read_file(self, source: Path) -> dict:
        """Add a shared look to the saved ones. Returns it."""
        try:
            with zipfile.ZipFile(source) as archive:
                if archive.getinfo("look.json").file_size > 1024 * 1024:
                    raise ValueError("too large")
                data = json.loads(archive.read("look.json"))
                look = clean(data["look"])
                look["image"] = self._unpack(archive, look["image"])
                name = str(data.get("name") or source.stem)
        except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as error:
            raise LookError("That's not a Tapedeck theme, or the file is broken") from error

        with self._lock:
            taken = {entry["name"].casefold() for entry in self.saved}
            unique, number = name, 2
            while unique.casefold() in taken:
                unique, number = f"{name} {number}", number + 1
            self.save_as(unique, look)
            return self.saved[-1]

    def _unpack(self, archive: zipfile.ZipFile, name: str) -> str:
        """Copy a shared background in under the name its contents give it."""
        if not name:
            return ""
        self._backgrounds.mkdir(parents=True, exist_ok=True)
        draft = self._backgrounds / f"incoming{Path(name).suffix}"
        try:
            with archive.open(name) as inside, draft.open("wb") as file:
                left = LARGEST_BACKGROUND
                # The size a zip claims can be wrong, so count what really comes out.
                while chunk := inside.read(1 << 20):
                    left -= len(chunk)
                    if left < 0:
                        raise ValueError("too large")
                    file.write(chunk)
            return self.add_background(draft)
        finally:
            draft.unlink(missing_ok=True)

    def _load(self) -> None:
        try:
            data = json.loads(self._path.read_text("utf-8"))
            self.current = clean(data["current"])
            self.saved = [
                {"name": str(entry["name"])[:60], "look": clean(entry["look"])}
                for entry in data["saved"]
            ]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("Could not read %s", self._path, exc_info=True)
            with contextlib.suppress(OSError):
                self._path.replace(self._path.with_name("looks.broken.json"))

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        draft = self._path.with_suffix(".tmp")
        data = {"current": self.current, "saved": self.saved}
        draft.write_text(json.dumps(data, indent=1, ensure_ascii=False), "utf-8")
        draft.replace(self._path)

    def _tidy(self) -> None:
        """Remove copied backgrounds that no look uses. Done at the start, so undo keeps working."""
        if not self._backgrounds.is_dir() or not self._path.exists():
            return
        used = {self.current["image"], *(entry["look"]["image"] for entry in self.saved)}
        for path in self._backgrounds.iterdir():
            if BACKGROUND_NAME.fullmatch(path.name) and path.name not in used:
                with contextlib.suppress(OSError):
                    path.unlink()
