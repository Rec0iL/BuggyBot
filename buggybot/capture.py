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
from functools import lru_cache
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
        take, note = _Take(self.window, lambda n: self.path.with_suffix(f".part{n}.mkv")), None
        try:
            take.start()
            self.started_at = time.monotonic()
            self.on_started()
            # a little longer than asked, cut to the exact length below
            while time.monotonic() - self.started_at < self.seconds + 0.7:
                if self._stop_evt.wait(0.05):
                    self.seconds = min(self.seconds, time.monotonic() - self.started_at)
                    break
                if note := take.step():
                    note += ", so the video is shorter"
                    break
        finally:
            take.finish()
        parts = [c.out for c in take.casts]
        lst = self.path.with_suffix(".parts.txt")
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", lst, "-t", str(self.seconds), "-c", "copy",
                            "-movflags", "+faststart", self.path], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        lst.unlink()
        if r.returncode or not self.path.is_file():
            self.path.unlink(missing_ok=True)
            shutil.move(parts[0], self.path.with_suffix(".mkv"))  # keep the footage even if it cannot be repackaged
            raise RuntimeError("the video could not be finished; raw footage kept in the session folder")
        for p in parts:
            p.unlink()
        return note


class ClipMode(threading.Thread):
    """Films a window all the time and keeps only the last KEEP seconds, like a dashcam.

    When the window closes, the footage stays and `on_event("lost")` asks for a new one, see `follow`.
    Other events: "on", "back", and "off" with the reason once it is over.
    """
    KEEP = 300
    SPARE = 30           # a clip is cut some seconds after it was asked for
    MIN_FREE = 2 * 10**9

    def __init__(self, window: dict, folder: Path, on_event):
        super().__init__(daemon=True, name="clipmode")
        self.window, self.folder, self.on_event = window, folder, on_event
        self._stop_evt, self._found = threading.Event(), threading.Event()
        self._lock = threading.Lock()  # segments are not deleted while a clip is cut from them
        self._takes: list[_Take] = []

    def stop(self) -> None:
        self._stop_evt.set()
        self._found.set()

    def follow(self, window: dict) -> None:
        self.window = window
        self._found.set()

    def run(self) -> None:
        error = ""
        try:
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder.mkdir(parents=True)
            self._roll()
        except Exception as e:
            error = str(e) or type(e).__name__
        with self._lock:
            shutil.rmtree(self.folder, ignore_errors=True)
        self.on_event("off", error)

    def _roll(self) -> None:
        size = None
        while not self._stop_evt.is_set():
            self._check_space()
            k = len(self._takes)
            take = _Take(self.window, lambda n: self.folder / f"{k:03}-{n:03}-%05d.ts", size)
            try:
                take.start()
                size = take.size
                self._takes.append(take)
                self.on_event("back" if k else "on", "")
                checked = time.monotonic()
                while not self._stop_evt.wait(0.05) and not take.step():
                    if time.monotonic() - checked > 5:
                        checked = time.monotonic()
                        self._check_space()
                        self._forget()
            except RuntimeError:
                if not k:
                    raise
                self._stop_evt.wait(1)  # a window that is only just opening
            finally:
                take.finish()
            if not self._stop_evt.is_set():
                self._found.clear()
                self.on_event("lost", "")
                self._found.wait()

    def _check_space(self) -> None:
        if shutil.disk_usage(self.folder).free < self.MIN_FREE:
            raise RuntimeError("there is too little free space on the disk")

    def _segments(self) -> list["_Segment"]:
        return [s for t in self._takes for c in t.casts for s in c.segments()]

    def _forget(self) -> None:
        with self._lock:
            left = 0.0
            for s in reversed(self._segments()):
                if left > self.KEEP + self.SPARE:
                    s.path.unlink(missing_ok=True)
                left += s.seconds

    def save(self, seconds: float, until: float, path: Path) -> tuple[float, float]:
        """Cut the last `seconds` (up to one more) filmed before `until` (time.monotonic). Returns the clip's length and when its picture ends."""
        with self._lock:
            use, got = [], 0.0
            for s in reversed(self._segments()):
                part = min(s.seconds, until - s.began)
                if part <= 0:
                    continue
                if got >= seconds:
                    break
                use.insert(0, (s, part))
                got += part
            if not use:
                raise RuntimeError("nothing was filmed yet")
            # nothing is encoded again, so begin at a full picture: there is one every second
            skip = max(0, int(got - seconds))
            length = got - skip
            lst = path.with_suffix(".parts.txt")
            # with lengths, because the newest file is still growing
            lst.write_text("".join(f"file '{s.path}'\nduration {s.seconds:.3f}\n" for s, _ in use))
            try:
                r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-ss", str(skip), "-i", lst,
                                    "-t", f"{length:.3f}", "-c", "copy", "-movflags", "+faststart", path],
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL)
            finally:
                lst.unlink()
            if r.returncode or not path.is_file():
                path.unlink(missing_ok=True)
                raise RuntimeError(r.stderr.strip()[-200:] or "the clip could not be cut")
            return length, use[-1][0].began + use[-1][1]


class _Segment:
    """A few seconds of footage; `began` is in time.monotonic."""

    def __init__(self, path: Path, cast: "_Cast"):
        self.path = path
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time,duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip().split(",")
        try:
            start, self.seconds = map(float, out)
        except ValueError:  # nothing in it yet
            start, self.seconds = TS_ZERO, 0.0
        self.began = cast.playing_since + start - TS_ZERO


TS_ZERO = 3600  # mpegtsmux starts counting here


class _Take:
    """Films one window through changes of its size, in one cast after the other.

    GStreamer's PipeWire source freezes when the window changes size, so each lasting new size gets a fresh stream.
    The old one runs until the new one delivers. All of them have the same picture size, so they can be joined.
    """

    def __init__(self, window: dict, name, size: tuple[int, int] | None = None):
        scale = min(1.0, 1920 / max(1, window["width"]))
        self.size = size or (_even(window["width"] * scale), _even(window["height"] * scale))
        self.window, self.name = window, name
        self.casts: list[_Cast] = []  # those that delivered
        self._newer: _Cast | None = None
        self._n = 0

    def _cast(self) -> "_Cast":
        self._n += 1
        return _Cast(self.window["id"], self.name(self._n - 1), self.size)

    def start(self) -> None:
        self.casts.append(self._cast())
        self.casts[0].wait_ready()

    def step(self) -> str | None:
        """Call often. Returns why it is over, if it is."""
        cast, newer = self.casts[-1], self._newer
        if cast.closed():
            return "the window was closed"
        if cast.failed():
            return "the video encoder stopped early"
        if newer is None and cast.resized():
            self._newer = self._cast()
        elif newer and newer.ready():
            self.casts.append(newer)
            self._newer = None
            cast.finish()  # may take seconds, its source is frozen
        elif newer and (newer.failed() or newer.closed()):
            self._drop()
            cast.size_changed_at = None  # do not try again until the size changes once more
        return None

    def _drop(self) -> None:
        self._newer.finish()
        for p in self._newer.files():
            p.unlink(missing_ok=True)
        self._newer = None

    def finish(self) -> None:
        if self._newer:  # it never delivered
            self._drop()
        if self.casts:
            self.casts[-1].finish()


@lru_cache
def encoder() -> tuple[str, ...]:
    """The graphics card if it can, so that a game keeps its processor. Takes a moment the first time."""
    card = ("nvh264enc", "zerolatency=true", "rc-mode=constqp", "qp-const-i=23", "qp-const-p=23", "qp-const-b=23", "gop-size=30")
    try:
        ok = subprocess.run(["gst-launch-1.0", "-q", "videotestsrc", "num-buffers=5", "!", "video/x-raw,format=NV12,width=640,height=360",
                             "!", *card, "!", "fakesink"], capture_output=True, stdin=subprocess.DEVNULL, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    return card if ok else ("x264enc", "speed-preset=veryfast", "tune=zerolatency", "pass=quant", "quantizer=23", "key-int-max=30", "option-string=scenecut=0")


class _Cast:
    """One window stream plus the encoder that writes it to `out`, or to many short files if the name has a % in it."""

    def __init__(self, window_id: str, out: Path, size: tuple[int, int]):
        if not HELPER.exists():
            raise RuntimeError("the window recorder is not installed (run install.sh)")
        self.out, self.t0 = out, time.monotonic()
        self.playing_since = self.t0
        self._done: dict[Path, _Segment] = {}  # closed files do not change any more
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
             f"video/x-raw,format=NV12,width={size[0]},height={size[1]},framerate=30/1,pixel-aspect-ratio=1/1",
             "!", *encoder(), "!", "h264parse", "config-interval=-1", "!",
             *(("splitmuxsink", "muxer=mpegtsmux", "sink=filesink buffer-mode=2",  # unbuffered; async-finalize sometimes hangs
                "max-size-time=10000000000", f"location={out}") if "%" in out.name else
               ("matroskamux", "!", "filesink", f"location={out}"))],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "LC_ALL": "C"})
        self.tail = ""
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.gst.stdout:
            if "GstPipeWireSrc:win.GstPad:src: caps" in line and (m := re.search(r"width=\(int\)(\d+), height=\(int\)(\d+)", line)):
                if self.sizes and m.groups() != self.sizes[-1]:
                    self.size_changed_at = time.monotonic()
                self.sizes.append(m.groups())
            elif line.startswith("Setting pipeline to PLAYING"):
                self.playing_since = time.monotonic()
            elif "ERROR" in line or "WARN" in line:
                self.tail = line.strip()[-200:]

    def files(self) -> list[Path]:
        return sorted(self.out.parent.glob(re.sub(r"%\d+d", "*", self.out.name)))

    def segments(self) -> list[_Segment]:
        files = self.files()
        for p in files[:-1]:
            if p not in self._done:
                self._done[p] = _Segment(p, self)
        return [self._done.get(p) or _Segment(p, self) for p in files]

    def ready(self) -> bool:
        return any(p.stat().st_size > 0 for p in self.files())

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
