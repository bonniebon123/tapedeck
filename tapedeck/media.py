"""Lets the page show backgrounds and play downloads.

A page can't open files from the disk, so this serves the few it's told about,
to this computer only, under an address nobody else can guess.
"""

import contextlib
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TYPES = {
    "mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/mp4", "webm": "video/webm",
    "mkv": "video/x-matroska", "avi": "video/x-msvideo",
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "opus": "audio/ogg", "ogg": "audio/ogg",
    "flac": "audio/flac", "wav": "audio/wav",
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
    "avif": "image/avif", "bmp": "image/bmp", "gif": "image/gif",
}  # fmt: skip
CHUNK = 256 * 1024


def kind_of(path: Path) -> str:
    """video, audio, image, or nothing for files the player has no use for."""
    return TYPES.get(path.suffix.lower().lstrip("."), "").split("/")[0]


class MediaServer:
    def __init__(self):
        self._secret = secrets.token_urlsafe(24)
        self._files: dict[str, Path] = {}
        self._server: ThreadingHTTPServer | None = None
        self._lock = threading.Lock()

    def link(self, path: Path) -> str:
        """An address the page can load this file from."""
        with self._lock:
            if self._server is None:
                self._start()
            known = next((key for key, other in self._files.items() if other == path), None)
            key = known or secrets.token_urlsafe(8)
            self._files[key] = path
            return f"http://127.0.0.1:{self._server.server_port}/{self._secret}/{key}"

    def shut_down(self) -> None:
        if self._server:
            threading.Thread(target=self._server.shutdown, daemon=True).start()

    def _start(self) -> None:
        media = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                media._answer(self)

            do_HEAD = do_GET

            def log_message(self, *_):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True, name="media").start()

    def _answer(self, request: BaseHTTPRequestHandler) -> None:
        _, secret, key = (request.path.split("?")[0].split("/") + ["", ""])[:3]
        path = self._files.get(key)
        if not secrets.compare_digest(secret.encode(), self._secret.encode()) or not path:
            return refuse(request, 404)
        try:
            file = path.open("rb")
        except OSError:
            return refuse(request, 404)
        with file, contextlib.suppress(ConnectionError):
            size = path.stat().st_size
            wanted = read_range(request.headers.get("Range"), size)
            if wanted is None:
                return refuse(request, 416)
            start, end = wanted
            request.send_response(206 if request.headers.get("Range") else 200)
            request.send_header("Content-Type", TYPES.get(path.suffix.lower().lstrip("."), ""))
            request.send_header("Content-Length", str(end - start))
            request.send_header("Accept-Ranges", "bytes")
            request.send_header("X-Content-Type-Options", "nosniff")
            # The page reads the background's colours, which browsers only allow with this.
            request.send_header("Access-Control-Allow-Origin", "*")
            if request.headers.get("Range"):
                request.send_header("Content-Range", f"bytes {start}-{end - 1}/{size}")
            request.end_headers()
            if request.command == "HEAD":
                return
            file.seek(start)
            left = end - start
            while left > 0 and (chunk := file.read(min(CHUNK, left))):
                request.wfile.write(chunk)
                left -= len(chunk)


def refuse(request: BaseHTTPRequestHandler, status: int) -> None:
    request.send_response(status)
    request.send_header("Content-Length", "0")
    request.end_headers()


def read_range(header: str | None, size: int) -> tuple[int, int] | None:
    """The part of a file that's asked for, end not included. None if it doesn't exist."""
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    if not match or match.groups() == ("", ""):
        return 0, size
    first, last = match.groups()
    if not first:
        return max(0, size - int(last)), size
    start = int(first)
    end = min(int(last) + 1, size) if last else size
    return (start, end) if start < end else None
