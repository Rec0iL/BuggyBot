"""What the user is looking at: focused window info, screenshot, and window video (KDE Plasma on Wayland)."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import ClassInfo, QObject, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusInterface

HELPER = Path.home() / ".local/lib/buggybot/buggybot-windowcast"
_KWIN_SCRIPT = """
const w = workspace.activeWindow;
callDBus("%s", "/focus", "org.buggybot.Focus", "report", w ? [String(w.internalId), w.caption, w.resourceClass,
    String(Math.round(w.frameGeometry.x)), String(Math.round(w.frameGeometry.y)),
    String(Math.round(w.frameGeometry.width)), String(Math.round(w.frameGeometry.height))].join("\\n") : "");
"""


@ClassInfo({"D-Bus Interface": "org.buggybot.Focus"})
class FocusProbe(QObject):
    """Asks KWin for the focused window. Wayland hides this from apps, a KWin script may see it."""
    found = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bus = QDBusConnection.sessionBus()
        self._bus.registerObject("/focus", self, QDBusConnection.RegisterOption.ExportAllSlots)
        self._n = 0

    def ask(self) -> None:
        """Emits `found` with id/title/app/x/y/width/height, or never if this is not KWin (callers need a timeout)."""
        self._n += 1
        name = f"buggybot-{os.getpid()}-{self._n}"
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(_KWIN_SCRIPT % self._bus.baseService())
        kwin = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", self._bus)
        reply = kwin.call("loadScript", f.name, name).arguments()
        if reply and isinstance(reply[0], int) and reply[0] >= 0:
            QDBusInterface("org.kde.KWin", f"/Scripting/Script{reply[0]}", "org.kde.kwin.Script", self._bus).call("run")
        kwin.call("unloadScript", name)
        os.unlink(f.name)

    @Slot(str)
    def report(self, text: str) -> None:
        p = text.split("\n")
        # a window title may contain line breaks, so read the fixed fields from the ends
        self.found.emit({"id": p[0], "title": " ".join(p[1:-5]), "app": p[-5],
                         **dict(zip(("x", "y", "width", "height"), map(int, p[-4:])))} if len(p) >= 7 else {})


def screenshot(path: Path) -> None:
    """Capture the focused window. Raises RuntimeError with a readable reason."""
    try:
        r = subprocess.run(["spectacle", "-b", "-n", "-a", "-o", str(path)], capture_output=True, text=True, timeout=15)
    except FileNotFoundError:
        raise RuntimeError("Spectacle is not installed") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Spectacle did not answer") from None
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError(r.stderr.strip()[-200:] or "Spectacle saved no picture")


def _even(n: float) -> int:
    return max(2, int(n) // 2 * 2)


class Video(threading.Thread):
    """Films one window for exactly `seconds` or until stop(), whatever the user focuses or says meanwhile.

    `seconds` may be changed while running: filming starts before the spoken number is understood.
    `on_done(error)` runs in this thread; the file exists if anything was filmed.
    """

    def __init__(self, window: dict, path: Path, seconds: float, on_done, on_started=lambda: None):
        super().__init__(daemon=True, name="video")
        self.window, self.path, self.seconds = window, path, seconds
        self.on_done, self.on_started = on_done, on_started
        self.started_at: float | None = None
        self._stop_evt = threading.Event()

    def stop(self) -> None:
        self._stop_evt.set()

    def elapsed(self) -> float:
        return 0.0 if self.started_at is None else time.monotonic() - self.started_at

    def run(self) -> None:
        try:
            error = self._film()
        except Exception as e:
            error = str(e) or type(e).__name__
        self.on_done(error)

    def _film(self) -> str | None:
        """Film in parts: GStreamer's PipeWire source freezes when the window changes size, so each lasting
        new size gets a fresh stream. The old one runs until the new one delivers, then all parts are joined."""
        parts: list[Path] = []

        def next_part() -> _Cast:
            parts.append(self.path.with_suffix(f".part{len(parts)}.mkv"))
            return _Cast(self.window["id"], parts[-1], size)

        scale = min(1.0, 1920 / max(1, self.window["width"]))
        size = _even(self.window["width"] * scale), _even(self.window["height"] * scale)
        cast, newer, note = None, None, None
        try:
            cast = next_part()
            cast.wait_ready()
            self.started_at = time.monotonic()
            self.on_started()
            # a little longer than asked, cut to the exact length below
            while time.monotonic() - self.started_at < self.seconds + 0.7:
                if self._stop_evt.wait(0.05):
                    self.seconds = min(self.seconds, time.monotonic() - self.started_at)
                    break
                if cast.closed():
                    note = "the window was closed, so the video is shorter"
                    break
                if cast.failed():
                    note = "the video encoder stopped early"
                    break
                if newer is None and cast.resized():
                    newer = next_part()
                elif newer and newer.ready():
                    cast.finish()
                    cast, newer = newer, None
                elif newer and (newer.failed() or newer.closed()):
                    newer.finish()
                    parts.pop().unlink(missing_ok=True)
                    newer = None
                    cast.size_changed_at = None  # do not try again until the size changes once more
        finally:
            for c in (newer, cast):
                if c:
                    c.finish()
        if newer:  # it never delivered
            parts.pop().unlink(missing_ok=True)
        lst = self.path.with_suffix(".parts.txt")
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", lst, "-t", str(self.seconds), "-c", "copy",
                            "-movflags", "+faststart", self.path], capture_output=True, text=True)
        lst.unlink()
        if r.returncode or not self.path.is_file():
            self.path.unlink(missing_ok=True)
            shutil.move(parts[0], self.path.with_suffix(".mkv"))  # keep the footage even if it cannot be repackaged
            raise RuntimeError("the video could not be finished; raw footage kept in the session folder")
        for p in parts:
            p.unlink()
        return note


class _Cast:
    """One window stream plus the encoder that writes it to `out`."""

    def __init__(self, window_id: str, out: Path, size: tuple[int, int]):
        if not HELPER.exists():
            raise RuntimeError("the window recorder is not installed (run install.sh)")
        self.out, self.t0 = out, time.monotonic()
        self.sizes: list[str] = []
        self.size_changed_at: float | None = None
        self.gst = None
        self.cast = subprocess.Popen([HELPER, window_id], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        line = self.cast.stdout.readline().strip()
        if not line.startswith("node "):
            self.finish()
            raise RuntimeError(line.removeprefix("error ") or "KWin did not start the stream")
        # keepalive: KWin only sends changed frames. -v reports the window size whenever it changes.
        self.gst = subprocess.Popen(
            ["gst-launch-1.0", "-v", "-e", "pipewiresrc", "name=win", f"path={line[5:]}", "do-timestamp=true",
             "keepalive-time=100", "!", "queue", "!", "videoconvert", "!", "videoscale", "add-borders=true", "!", "videorate", "!",
             f"video/x-raw,format=I420,width={size[0]},height={size[1]},framerate=30/1,pixel-aspect-ratio=1/1",
             "!", "x264enc", "speed-preset=veryfast", "tune=zerolatency", "pass=quant", "quantizer=23", "key-int-max=60",
             "!", "h264parse", "!", "matroskamux", "!", "filesink", f"location={out}"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "LC_ALL": "C"})
        self.tail = ""
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.gst.stdout:
            if "GstPipeWireSrc:win.GstPad:src: caps" in line and (m := re.search(r"width=\(int\)(\d+), height=\(int\)(\d+)", line)):
                if self.sizes and m.groups() != self.sizes[-1]:
                    self.size_changed_at = time.monotonic()
                self.sizes.append(m.groups())
            elif "ERROR" in line or "WARN" in line:
                self.tail = line.strip()[-200:]

    def ready(self) -> bool:
        return self.out.exists() and self.out.stat().st_size > 0

    def wait_ready(self) -> None:
        while not self.ready():
            if self.failed():
                raise RuntimeError("video encoder failed: " + (self.tail or "no picture arrived"))
            time.sleep(0.02)

    def failed(self) -> bool:
        return self.gst.poll() is not None or (not self.ready() and time.monotonic() - self.t0 > 10)

    def closed(self) -> bool:
        return self.cast.poll() is not None

    def resized(self) -> bool:
        """The window has a new size and kept it for a moment (not in the middle of dragging)."""
        return self.size_changed_at is not None and time.monotonic() - self.size_changed_at > 0.3

    def finish(self) -> None:
        if self.gst and self.gst.poll() is None:
            self.gst.send_signal(signal.SIGINT)  # -e: finish the file properly
            try:
                self.gst.wait(8)
            except subprocess.TimeoutExpired:
                self.gst.kill()
        self.cast.stdin.close()
        try:
            self.cast.wait(2)
        except subprocess.TimeoutExpired:
            self.cast.kill()
