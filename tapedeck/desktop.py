"""What makes the window a proper Windows one: its shape, tray icon, taskbar and clipboard.

Everything here quietly does nothing on other systems, where the window keeps
its normal frame.
"""

import contextlib
import ctypes
import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from tapedeck.settings import config_dir

log = logging.getLogger(__name__)

WINDOWS = sys.platform == "win32"
SIZE, SMALLEST = (540, 780), (380, 460)
MINI_SIZE, MINI_SMALLEST = (440, 92), (320, 92)

LINKS = re.compile(
    r"https?://(?:[\w-]+\.)*(?:youtube\.com|youtu\.be|tiktok\.com|instagram\.com|spotify\.com)/\S+",
    re.IGNORECASE,
)

EDGES = ("n", "e", "s", "w", "ne", "se", "sw", "nw")


class Desktop:
    def __init__(self):
        self._window = None
        self._form = None
        self._form_handle = 0
        self._path = config_dir() / "window.json"
        self._state = self._load()
        self._corner, self._opacity = 16, 100
        self._full_size = None  # the bounds to go back to after mini mode
        self._tray = None
        self._taskbar = None
        self._progress = None
        self._following = threading.Lock()
        self._own_frame = WINDOWS
        self._asleep = False
        self._unread: list[tuple[str, dict]] = []  # messages for a page that's asleep
        self._watching = threading.Event()
        self._on_link: Callable[[str], None] | None = None
        self._ignore_link = ""
        self.tray_on_close = False
        self._quitting = False

    @property
    def pinned(self) -> bool:
        return bool(self._state.get("pinned"))

    @property
    def active(self) -> bool:
        """Whether this is the window in front."""
        return not self._form or ctypes.windll.user32.GetForegroundWindow() == self._form_handle

    @property
    def stays_open(self) -> bool:
        """Whether closing only hides the window."""
        return self.tray_on_close and not self._quitting and bool(self._form)

    def attach(self, window, icon: Path) -> None:
        self._window = window
        if WINDOWS:
            window.events.before_show += lambda: self._prepare(icon)
            window.events.minimized += lambda: self.tell_page("visible", on=False)
            window.events.restored += lambda: self.tell_page("visible", on=True)

    def tell_page(self, kind: str, **details) -> None:
        if self._asleep:
            self._unread.append((kind, details))
        elif self._window:
            detail = json.dumps({"kind": kind, **details})
            code = f"window.dispatchEvent(new CustomEvent('tapedeck', {{detail: {detail}}}))"
            threading.Thread(target=self._window.run_js, args=(code,), daemon=True).start()

    # Sleeping. A page nobody can see gives most of its memory back and does nothing at all.

    def rest(self) -> None:
        if self._form:
            # The page is still waiting for an answer, so let it have that first.
            threading.Timer(0.3, lambda: self._run(self._sleep)).start()

    def _out_of_sight(self) -> bool:
        from System.Windows.Forms import FormWindowState

        return not self._form.Visible or self._form.WindowState == FormWindowState.Minimized

    def _sleep(self) -> None:
        from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Memory

        view = self._form.browser.webview
        if self._asleep or not self._out_of_sight() or not view.CoreWebView2:
            return
        self._asleep = True
        view.Visible = False  # it only sleeps when it's hidden itself
        view.CoreWebView2.MemoryUsageTargetLevel = Memory.Low
        view.CoreWebView2.TrySuspendAsync()

    def _hide(self) -> None:
        # Hiding the window alone doesn't tell the page, which then refuses to sleep.
        self._form.browser.webview.Visible = False
        self._form.Hide()

    def _wake(self) -> None:
        if self._out_of_sight():
            return
        if not self._asleep:
            self._form.browser.webview.Visible = True
            return
        from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Memory

        view = self._form.browser.webview
        view.CoreWebView2.Resume()
        view.CoreWebView2.MemoryUsageTargetLevel = Memory.Normal
        view.Visible = True
        self._asleep = False
        unread, self._unread = self._unread, []
        for kind, details in [("visible", {"on": True}), *unread]:
            self.tell_page(kind, **details)

    # Moving and sizing. A window without a frame has to follow the mouse itself.

    def drag(self) -> None:
        self._follow("")

    def resize(self, edge: str) -> None:
        if edge in EDGES:
            self._follow(edge)

    def _follow(self, edge: str) -> None:
        if self._form and not self._following.locked():
            threading.Thread(target=self._follow_mouse, args=(edge,), daemon=True).start()

    def _follow_mouse(self, edge: str) -> None:
        """Move the window, or one of its edges, until the mouse button is let go."""
        with self._following:
            start = mouse_position()
            bounds = self._run(lambda: self._ready_to_move(start), wait=True)
            if not bounds:
                return
            handle, smallest = bounds.pop(), bounds.pop()
            last = None
            while mouse_is_down():
                x, y = mouse_position()
                if (x, y) != last:
                    last = (x, y)
                    place = moved(bounds, edge, x - start[0], y - start[1], smallest)
                    # Leaves the order of windows and the keyboard focus alone.
                    ctypes.windll.user32.SetWindowPos(handle, None, *place, 0x0014)
                time.sleep(0.007)

    def _ready_to_move(self, mouse: tuple[int, int]) -> list:
        from System.Windows.Forms import FormWindowState

        form = self._form
        if form.WindowState == FormWindowState.Maximized:
            # Pulling a maximized window down makes it normal again, under the mouse.
            across = (mouse[0] - form.Left) / max(1, form.Width)
            form.WindowState = FormWindowState.Normal
            form.Left, form.Top = int(mouse[0] - form.Width * across), mouse[1] - 20
            self.tell_page("restored")
        smallest = (form.MinimumSize.Width, form.MinimumSize.Height)
        return [form.Left, form.Top, form.Width, form.Height, smallest, self._handle()]

    def minimize(self) -> None:
        if self._window:
            self._window.minimize()

    def toggle_maximize(self) -> bool:
        """Returns whether the window is maximized now."""
        if not self._form:
            return False

        def toggle():
            from System.Drawing import Rectangle
            from System.Windows.Forms import FormWindowState, Screen

            if self._form.WindowState == FormWindowState.Maximized:
                self._form.WindowState = FormWindowState.Normal
                return False
            screen = Screen.FromControl(self._form)
            area, whole = screen.WorkingArea, screen.Bounds
            # Without this a window with no frame would cover the taskbar.
            self._form.MaximizedBounds = Rectangle(
                area.X - whole.X, area.Y - whole.Y, area.Width, area.Height
            )
            self._form.WindowState = FormWindowState.Maximized
            return True

        return bool(self._run(toggle, wait=True))

    def close(self) -> None:
        if self._form:
            # The page is still waiting for an answer, so let it have that first.
            threading.Timer(0.1, lambda: self._run(self._form.Close)).start()
        elif self._window:
            self._window.destroy()

    def quit(self) -> None:
        self._quitting = True
        self.close()

    def stay(self) -> None:
        """Closing was called off."""
        self._quitting = False

    def bring_back(self) -> None:
        """Show the window, wherever it was hiding."""

        def show():
            from System.Windows.Forms import FormWindowState

            self._form.Show()
            self._wake()
            if self._form.WindowState == FormWindowState.Minimized:
                self._form.WindowState = FormWindowState.Normal
            self._form.Activate()

        self._run(show, wait=True)
        self.tell_page("visible", on=True)

    def pin(self, on: bool) -> None:
        self._state["pinned"] = bool(on)
        self._run(lambda: setattr(self._form, "TopMost", bool(on)))
        self._save()

    def mini(self, on: bool) -> None:
        def change():
            from System.Drawing import Size
            from System.Windows.Forms import FormWindowState

            scale = self._form._scale
            if on and not self._full_size:
                self._form.WindowState = FormWindowState.Normal
                self._full_size = self._form.Bounds
                self._form.MinimumSize = Size(*(int(n * scale) for n in MINI_SMALLEST))
                self._form.Size = Size(*(int(n * scale) for n in MINI_SIZE))
            elif not on and self._full_size:
                self._form.MinimumSize = Size(*(int(n * scale) for n in SMALLEST))
                place = self._form.Location
                self._form.Size = self._full_size.Size
                self._form.Location = place
                self._full_size = None
                self._keep_on_screen()

        self._run(change)

    def set_look(self, corner: int, opacity: int) -> None:
        self._corner, self._opacity = corner, opacity
        self._run(self._show_look)

    def set_frame(self, own: bool) -> None:
        """Switch between the frame the page draws and the normal Windows one."""
        own = own and WINDOWS
        if own == self._own_frame:
            return
        self._own_frame = own

        def change():
            from System.Windows.Forms import FormBorderStyle

            size = self._form.Size
            self._form.FormBorderStyle = getattr(FormBorderStyle, "None" if own else "Sizable")
            if own:
                self._ask_for_taskbar_behaviour()
            self._form.Size = size
            self._show_look()

        self._run(change)

    def _show_look(self) -> None:
        self._form.Opacity = self._opacity / 100 if self._own_frame else 1
        self._shape()

    def _ask_for_taskbar_behaviour(self) -> None:
        """A window without a frame can't be minimized from the taskbar unless it says so."""
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(self._handle(), -16)
        user32.SetWindowLongW(self._handle(), -16, style | 0x00020000 | 0x00080000)

    # Telling the user things

    def notify(self, title: str, text: str) -> None:
        """A Windows notification, unless Tapedeck is what they're looking at."""

        def show():
            from System.Windows.Forms import Form, ToolTipIcon

            if self._tray and Form.ActiveForm is None:
                # Windows refuses titles over 63 characters and empty texts.
                self._tray.ShowBalloonTip(
                    5000, title[:63], text[:250] or " ", getattr(ToolTipIcon, "None")
                )

        self._run(show)

    def progress(self, percent: float | None) -> None:
        """Progress on the taskbar button. None takes it away."""
        percent = None if percent is None else int(percent)
        if not self._form or percent == self._progress:
            return
        self._progress = percent
        self._run(lambda: self._taskbar and self._taskbar.show(self._handle(), percent))

    def fonts(self) -> list[str]:
        if not WINDOWS or not self._form:
            return ["Segoe UI", "Arial", "Georgia", "Verdana", "Consolas"]
        from System.Drawing.Text import InstalledFontCollection

        return [family.Name for family in InstalledFontCollection().Families if family.Name]

    # Clipboard

    def watch_clipboard(self, on: bool, on_link: Callable[[str], None]) -> None:
        self._on_link = on_link
        if not on:
            self._watching.clear()
        elif WINDOWS and not self._watching.is_set():
            self._watching.set()
            threading.Thread(target=self._watch, daemon=True, name="clipboard").start()

    def clipboard_text(self) -> str:
        def read():
            from System.Windows.Forms import Clipboard

            return Clipboard.GetText() if Clipboard.ContainsText() else ""

        return str(self._run(read, wait=True) or "")

    def _watch(self) -> None:
        number = ctypes.windll.user32.GetClipboardSequenceNumber
        seen = number()
        while self._watching.is_set():
            time.sleep(0.6)
            if (latest := number()) == seen:
                continue
            seen = latest
            try:
                link = LINKS.fullmatch(self.clipboard_text().strip())
            except Exception:  # another program can be holding the clipboard
                continue
            if link and link[0] != self._ignore_link and self._on_link:
                self._ignore_link = link[0]
                self._on_link(link[0])

    # Inner workings

    def _handle(self) -> int:
        return self._form.Handle.ToInt64()

    def _run(self, action: Callable, wait: bool = False):
        """Do something on the window's own thread, which Windows insists on."""
        if not self._form or self._form.IsDisposed:
            return None
        from System import Action

        result = []

        def safely():
            try:
                result.append(action())
            except Exception:
                log.exception("A window action failed")

        if not self._form.InvokeRequired:
            safely()
        elif wait:
            self._form.Invoke(Action(safely))
        else:
            self._form.BeginInvoke(Action(safely))
        return result[0] if result else None

    def _prepare(self, icon: Path) -> None:
        self._form = self._window.native
        self._form_handle = self._run(self._handle, wait=True)
        self._run(lambda: self._set_up(icon), wait=True)

    def _set_up(self, icon: Path) -> None:
        from System.Drawing import Rectangle, Size
        from System.Windows.Forms import FormStartPosition, Screen

        self._form.FormClosing += self._on_form_closing
        self._ask_for_taskbar_behaviour()

        # Losing the frame also made it smaller.
        self._form.Size = Size(*(int(n * self._form._scale) for n in SIZE))
        bounds = [self._state.get(key) for key in ("x", "y", "width", "height")]
        if all(type(value) is int for value in bounds):
            title_bar = Rectangle(bounds[0], bounds[1], max(1, bounds[2]), 40)
            if any(
                Rectangle.Intersect(screen.WorkingArea, title_bar).Width > 100
                for screen in Screen.AllScreens
            ):
                self._form.StartPosition = FormStartPosition.Manual
                self._form.Bounds = Rectangle(*bounds)
        self._form.TopMost = self.pinned
        self._keep_on_screen()
        self._shape()
        self._form.Resize += self._on_resize
        self._form.Activated += lambda *_: self.tell_page("active", on=True)
        self._form.Deactivate += lambda *_: self.tell_page("active", on=False)
        self._make_tray(icon)
        with contextlib.suppress(OSError):
            self._taskbar = Taskbar()

    def _on_resize(self, *_) -> None:
        self._shape()
        self._wake()

    def _keep_on_screen(self) -> None:
        """Shrink and move the window if it doesn't fit on its screen."""
        from System.Windows.Forms import Screen

        area = Screen.FromControl(self._form).WorkingArea
        form = self._form
        form.Width, form.Height = min(form.Width, area.Width), min(form.Height, area.Height)
        form.Top = max(area.Top, min(form.Top, area.Bottom - 60))

    def _shape(self) -> None:
        from System.Windows.Forms import FormWindowState

        width, height = self._form.Width, self._form.Height
        round_by = int(self._corner * self._form._scale) * 2
        maximized = self._form.WindowState == FormWindowState.Maximized
        if maximized or not round_by or not self._own_frame:
            region = 0
        else:
            region = ctypes.windll.gdi32.CreateRoundRectRgn(
                0, 0, width + 1, height + 1, round_by, round_by
            )
        ctypes.windll.user32.SetWindowRgn(self._handle(), region, True)

    def _make_tray(self, icon: Path) -> None:
        from System.Drawing import Icon
        from System.Windows.Forms import ContextMenuStrip, MouseButtons, NotifyIcon

        menu = ContextMenuStrip()
        menu.Items.Add("Open Tapedeck").Click += lambda *_: self.bring_back()
        menu.Items.Add("Quit").Click += lambda *_: self.quit()
        self._tray = NotifyIcon()
        self._tray.Icon = Icon(str(icon)) if icon.is_file() else self._form.Icon
        self._tray.Text = "Tapedeck"
        self._tray.ContextMenuStrip = menu
        self._tray.BalloonTipClicked += lambda *_: self.bring_back()

        def clicked(_, event):
            if event.Button == MouseButtons.Left:
                self.bring_back()

        self._tray.MouseClick += clicked
        self._tray.Visible = True

    def _on_form_closing(self, _form, event) -> None:
        """Runs after everything else had its say, and overrules it when Windows shuts down."""
        from System.Windows.Forms import CloseReason

        if event.CloseReason in (CloseReason.WindowsShutDown, CloseReason.TaskManagerClosing):
            event.Cancel = False

    def closing(self) -> bool:
        """Get ready to close. Returns whether the window went to the tray instead."""
        if self._form:
            self._remember()
            if self.stays_open:
                self._run(self._hide)
                self.tell_page("visible", on=False)
                return True
        self._watching.clear()
        if self._tray:
            self._run(self._tray.Dispose)  # or the icon stays until the mouse passes over it
        return False

    def _remember(self) -> None:
        from System.Windows.Forms import FormWindowState

        form = self._form
        normal = form.WindowState == FormWindowState.Normal
        bounds = form.Bounds if normal else form.RestoreBounds
        size = self._full_size or bounds
        self._state |= {"x": bounds.X, "y": bounds.Y, "width": size.Width, "height": size.Height}
        self._save()

    def _load(self) -> dict:
        try:
            data = json.loads(self._path.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        with contextlib.suppress(OSError):
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(self._state), "utf-8")


def moved(bounds: list[int], edge: str, x: int, y: int, smallest: tuple[int, int]) -> list[int]:
    """Where a window goes when it, or one of its edges, is dragged by x and y."""
    left, top, width, height = bounds
    if not edge:
        return [left + x, top + y, width, height]
    if "e" in edge:
        width = max(smallest[0], width + x)
    if "s" in edge:
        height = max(smallest[1], height + y)
    if "w" in edge:  # the right edge stays where it is
        width = max(smallest[0], width - x)
        left = bounds[0] + bounds[2] - width
    if "n" in edge:
        height = max(smallest[1], height - y)
        top = bounds[1] + bounds[3] - height
    return [left, top, width, height]


def mouse_position() -> tuple[int, int]:
    point = (ctypes.c_long * 2)()
    ctypes.windll.user32.GetCursorPos(point)
    return point[0], point[1]


def mouse_is_down() -> bool:
    user32 = ctypes.windll.user32
    button = 2 if user32.GetSystemMetrics(23) else 1  # the buttons can be swapped
    return bool(user32.GetAsyncKeyState(button) & 0x8000)


class Taskbar:
    """The progress bar on the taskbar button, through the ITaskbarList3 interface."""

    def __init__(self):
        ole32 = ctypes.OleDLL("ole32")
        kind, interface = (ctypes.c_byte * 16)(), (ctypes.c_byte * 16)()
        ole32.CLSIDFromString("{56FDF344-FD6D-11D0-958A-006097C9A090}", kind)
        ole32.CLSIDFromString("{EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF}", interface)
        self._object = ctypes.c_void_p()
        ole32.CoCreateInstance(kind, None, 1, interface, ctypes.byref(self._object))
        self._call(3, ())  # HrInit

    def show(self, window: int, percent: int | None) -> None:
        state = 0 if percent is None else 2
        self._call(10, (ctypes.c_void_p, ctypes.c_int), window, state)
        if percent is not None:
            wide = ctypes.c_ulonglong
            self._call(9, (ctypes.c_void_p, wide, wide), window, max(1, percent), 100)

    def _call(self, position: int, kinds: tuple, *values) -> None:
        table = ctypes.cast(self._object, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        method = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[position])
        method(self._object, *values)


def only_copy(on_second: Callable[[], None]) -> bool:
    """Whether this is the only Tapedeck running. If not, the other one comes to the front."""
    if not WINDOWS:
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateEventW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.SetEvent.argtypes = [ctypes.c_void_p]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    name = "Local\\Tapedeck-" + hashlib.sha256(str(config_dir()).encode()).hexdigest()[:16]
    # After an update the old copy may need a moment to close.
    patience = time.monotonic() + (15 if os.environ.pop("TAPEDECK_RESTART", "") else 0)
    while True:
        event = kernel32.CreateEventW(None, False, False, name)
        if ctypes.get_last_error() != 183:  # already exists
            break
        if time.monotonic() >= patience:
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
            kernel32.SetEvent(event)
            return False
        kernel32.CloseHandle(event)
        time.sleep(0.2)

    def wait():
        while kernel32.WaitForSingleObject(event, 0xFFFFFFFF) == 0:
            on_second()

    threading.Thread(target=wait, daemon=True, name="second-copy").start()
    return True
