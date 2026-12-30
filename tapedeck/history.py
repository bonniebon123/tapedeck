"""What has been downloaded, kept in history.json next to the settings."""

import json
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path

from tapedeck.settings import config_dir

log = logging.getLogger(__name__)

MOST_ENTRIES = 1000


class History:
    def __init__(self):
        self._lock = threading.Lock()
        self._path = config_dir() / "history.json"
        self._pictures = config_dir() / "pictures"
        self._entries = self._load()

    def entries(self) -> list[dict]:
        """Newest first."""
        with self._lock:
            return list(reversed(self._entries))

    def get(self, entry_id: str) -> dict:
        return next(entry for entry in self.entries() if entry["id"] == entry_id)

    def last_time(self, url: str) -> str | None:
        """When this link was last downloaded."""
        return next((entry["when"] for entry in self.entries() if entry["url"] == url), None)

    def picture(self, entry_id: str) -> Path:
        """Where the small picture of an entry is, if it has one."""
        return self._pictures / f"{entry_id}.jpg"

    def add(self, *, url: str, title: str, choice: dict, folder: Path, files: list[Path]) -> str:
        """Returns the id of the new entry."""
        entry = {
            "id": uuid.uuid4().hex,
            "when": datetime.now().astimezone().isoformat(timespec="seconds"),
            "url": url,
            "title": title,
            **choice,
            "folder": str(folder),
            "files": [str(path) for path in files],
        }
        with self._lock:
            self._entries.append(entry)
            for old in self._entries[:-MOST_ENTRIES]:
                self.picture(old["id"]).unlink(missing_ok=True)
            self._entries = self._entries[-MOST_ENTRIES:]
            self._save()
        return entry["id"]

    def remove(self, entry_id: str) -> None:
        with self._lock:
            self._entries = [entry for entry in self._entries if entry["id"] != entry_id]
            self._save()
            self.picture(Path(entry_id).name).unlink(missing_ok=True)

    def clear(self) -> None:
        with self._lock:
            for entry in self._entries:
                self.picture(entry["id"]).unlink(missing_ok=True)
            self._entries = []
            self._path.unlink(missing_ok=True)

    def _load(self) -> list[dict]:
        needed = {"id", "when", "url", "title", "kind", "format", "quality", "folder", "files"}
        try:
            entries = json.loads(self._path.read_text("utf-8"))
            return [entry for entry in entries if needed <= entry.keys()]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError, AttributeError):
            log.warning("Could not read %s", self._path, exc_info=True)
            return []

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            draft = self._path.with_suffix(".tmp")
            draft.write_text(json.dumps(self._entries, indent=1, ensure_ascii=False), "utf-8")
            draft.replace(self._path)
        except OSError:
            # Losing a history entry shouldn't make a finished download look failed.
            log.warning("Could not write %s", self._path, exc_info=True)
