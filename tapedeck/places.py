"""Where downloads get saved.

A place is either a plain folder, or a parent folder whose most recent
subfolder is looked up again for every download.
"""

import os
import stat
from dataclasses import dataclass
from pathlib import Path


class PlaceError(Exception):
    """The place can't be used right now. The message is shown to the user."""


@dataclass(frozen=True)
class Place:
    name: str
    path: str
    newest: bool = False  # save into the most recent folder inside `path`
    sort_by: str = "modified"  # or "created"; only matters when `newest` is set

    @classmethod
    def from_dict(cls, data: dict) -> "Place":
        path = str(data["path"]).strip()
        if not path:
            raise ValueError("a place needs a path")
        return cls(
            name=str(data.get("name") or "").strip() or Path(path).name or path,
            path=path,
            newest=bool(data.get("newest", False)),
            sort_by="created" if data.get("sort_by") == "created" else "modified",
        )

    def resolve(self) -> Path:
        folder = Path(self.path).expanduser()
        if not folder.is_dir():
            raise PlaceError(f"{folder} doesn't exist.")
        return newest_subfolder(folder, self.sort_by) if self.newest else folder


def newest_subfolder(parent: Path, sort_by: str = "modified") -> Path:
    newest, newest_time = None, float("-inf")
    try:
        with os.scandir(parent) as entries:
            for entry in entries:
                try:
                    if not entry.is_dir() or _is_hidden(entry):
                        continue
                    # DirEntry.stat() can be stale on Windows, so ask the disk.
                    timestamp = _timestamp(os.stat(entry.path), sort_by)
                except OSError:
                    continue
                if timestamp > newest_time:
                    newest, newest_time = Path(entry.path), timestamp
    except OSError as error:
        raise PlaceError(f"Can't read {parent}.") from error

    if newest is None:
        raise PlaceError(f"There are no folders in {parent} yet.")
    return newest


def _timestamp(info: os.stat_result, sort_by: str) -> float:
    if sort_by == "modified":
        return info.st_mtime
    # Linux has no portable creation time; ctime is the closest thing there.
    return getattr(info, "st_birthtime", info.st_ctime)


def _is_hidden(entry: os.DirEntry) -> bool:
    if entry.name.startswith("."):
        return True
    attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0))
