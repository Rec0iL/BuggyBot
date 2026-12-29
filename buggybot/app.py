"""BuggyBot's Qt side: microphone, session flow, tray, and the `app` object the QML talks to."""
from __future__ import annotations

import configparser
import os
import shutil
import signal
import sys
import threading
import time
import traceback
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import Property, QCoreApplication, QFileSystemWatcher, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QIcon
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSource, QMediaDevices, QSoundEffect
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from buggybot import acp, capture, report, store, wake
from buggybot.capture import ClipMode, FocusProbe, Video, screenshot
from buggybot.listener import SR, Listener
from buggybot.store import Session

HERE = Path(__file__).parent
ASSETS = HERE / "assets"
CLIP_S = 60        # "clip" without a length
CLIP_WAIT_S = 4    # the spoken length is final after about three seconds


def _reduced_motion() -> bool:
    """KDE: System Settings > Animation speed set to 'Instant'."""
    c = configparser.RawConfigParser(strict=False)
    try:
        c.read(Path.home() / ".config/kdeglobals", encoding="utf-8")
        return c.getfloat("KDE", "AnimationDurationFactor", fallback=1.0) == 0
    except (configparser.Error, ValueError):
        return False


class Mic(QObject):
    """16 kHz mono from the chosen microphone."""
    data = Signal(bytes)
    level = Signal(float)
    failed = Signal(str)

    def __init__(self, device_id: str, parent=None):
        super().__init__(parent)
        dev = next((d for d in QMediaDevices.audioInputs() if bytes(d.id()).decode(errors="replace") == device_id),
                   None) or QMediaDevices.defaultAudioInput()
        self._src = None
        if dev.isNull():
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(SR)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._src = QAudioSource(dev, fmt, self)
        self._src.setBufferSize(SR * 2)  # a second of slack if the UI is briefly busy
        self._src.stateChanged.connect(self._state)

    def start(self) -> bool:
        self._io = self._src.start() if self._src else None
        if not self._io:
            return False
        self._io.readyRead.connect(self._read)
        return True

    def stop(self) -> None:
        if self._src:
            self._src.stateChanged.disconnect(self._state)
            self._src.stop()
            self._src = None

    def _read(self) -> None:
        pcm = bytes(self._io.readAll())
        if pcm:
            self.data.emit(pcm)
            x = np.frombuffer(pcm[:len(pcm) // 2 * 2], np.int16).astype(np.float32) / 32768
            db = 20 * np.log10(max(1e-5, float(np.sqrt(np.mean(x * x)))))
            self.level.emit(min(1.0, max(0.0, (db + 55) / 45)))

    def _state(self, state) -> None:
        if state == QAudio.State.StoppedState and self._src and self._src.error() != QAudio.Error.NoError:
            self.failed.emit("The microphone stopped working")


class App(QObject):
    changed = Signal()            # state, status, error, step, video, recordings of the running session
    levelChanged = Signal()
    ticked = Signal()             # video countdown
    sessionsChanged = Signal()
    viewedChanged = Signal()
    settingsChanged = Signal()
    micsChanged = Signal()
    toast = Signal(str)
    pill = Signal(str, str)       # kind, text: short messages over other windows
    show = Signal()
    testChanged = Signal()
    modelsChanged = Signal()
    hearingChanged = Signal()
    _event = Signal(str, object)  # from worker threads into the main thread

    def __init__(self):
        super().__init__()
        self._settings = store.load_settings()
        self._state = "idle"      # idle, starting, waiting, recording, paused, processing, retake
        self._level = 0.0
        self._step = ""           # processing: media, transcribe, write
        self._step_info = ""
        self._session: Session | None = None
        self._then = ""           # after the last recording is finished: paused or review
        self._retake: dict | None = None  # one recording being spoken again
        self._busy_id = ""        # session being processed
        self._hearing = ""        # id of the bug Gemini is listening to
        self._viewed: Session | None = None
        self._mic: Mic | None = None
        self._listener: Listener | None = None
        self._video: Video | None = None
        self._clips: ClipMode | None = None
        self._clips_lost = False  # its window was closed
        self._clip_jobs: list[dict] = []  # asked for, not cut yet
        self._workers: list[threading.Thread] = []
        self._ears = None         # (key, vad, reader) kept between sessions
        self._probe_jobs: list[dict] = []
        self._window: dict = {}
        self._test = {"state": "idle", "heard": "", "match": ""}
        self._models = {a: {"state": "unknown", "list": [], "error": ""} for a in acp.AGENTS}
        self._event.connect(self._on_event)
        self._probe = FocusProbe(self)
        self._probe.found.connect(self._on_window)
        self._media_devices = QMediaDevices(self)
        self._media_devices.audioInputsChanged.connect(self.micsChanged)
        self._sounds = {}
        for name in ("listening", "done", "nothing"):
            self._sounds[name] = QSoundEffect(self)
            self._sounds[name].setSource(QUrl.fromLocalFile(str(ASSETS / f"{name}.wav")))
        self._tick = QTimer(self, interval=250)
        self._tick.timeout.connect(self.ticked)
        self._refind = QTimer(self, interval=2000)  # the filmed app was closed, maybe it comes back
        self._refind.timeout.connect(lambda: self._ask_window({"key": "follow"}))
        # agents change reports from outside, see mcp_server.py
        self._reports = QFileSystemWatcher(self)
        self._soon = QTimer(self, interval=300, singleShot=True)
        self._soon.timeout.connect(self._reports_changed)
        self._reports.directoryChanged.connect(lambda _: self._soon.start())
        self.sessionsChanged.connect(self._watch)
        self._watch()

    # ---------------------------------------------------------------- properties
    state = Property(str, lambda s: s._state, notify=changed)
    step = Property(str, lambda s: s._step, notify=changed)
    stepInfo = Property(str, lambda s: s._step_info, notify=changed)
    busyId = Property(str, lambda s: s._busy_id, notify=changed)
    level = Property(float, lambda s: s._level, notify=levelChanged)
    settings = Property("QVariantMap", lambda s: s._settings, notify=settingsChanged)
    test = Property("QVariantMap", lambda s: s._test, notify=testChanged)
    models = Property("QVariantMap", lambda s: s._models, notify=modelsChanged)
    hearing = Property(str, lambda s: s._hearing, notify=hearingChanged)
    reducedMotion = Property(bool, lambda s: _reduced_motion(), constant=True)

    def _video_info(self) -> dict:
        v = self._video
        if not v:
            return {"on": False, "timed": False, "seconds": 0}
        # a video without a spoken length counts up
        s = max(0, int(v.seconds - v.elapsed() + 0.99)) if v.job["timed"] else int(v.elapsed())
        return {"on": True, "timed": v.job["timed"], "seconds": s}

    video = Property("QVariantMap", _video_info, notify=ticked)
    clipMode = Property("QVariantMap", lambda s: {"on": bool(s._clips), "lost": s._clips_lost,
                                                  "title": s._clips.window["title"] if s._clips else ""}, notify=changed)
    retaking = Property("QVariantMap", lambda s: {"audio": s._retake["audio"], "seconds": s._retake["frames"] / SR}
                        if s._retake else {"audio": "", "seconds": 0}, notify=ticked)
    window = Property("QVariantMap", lambda s: s._window, notify=changed)

    def _items(self) -> list:
        return self._describe(self._session)["items"] if self._session else []

    items = Property("QVariantList", _items, notify=changed)

    def _mics(self) -> list:
        default = QMediaDevices.defaultAudioInput().description()
        return [{"id": "", "name": f"System default ({default})" if default else "System default (none found)"}] + [
            {"id": bytes(d.id()).decode(errors="replace"), "name": d.description()} for d in QMediaDevices.audioInputs()]

    mics = Property("QVariantList", _mics, notify=micsChanged)

    def _sessions(self) -> list:
        out = []
        for s in Session.all():
            if self._session and s.path == self._session.path:
                continue
            r = s.report
            out.append({"id": s.path.name, "started": s.meta["started"], "title": r["title"] if r else "",
                        "bugs": len(r["bugs"]) if r else 0,
                        "closed": sum(b["status"] in ("fixed", "wont_fix") for b in r["bugs"]) if r else 0, "recordings": len(s.items), "failed": bool(s.meta.get("error"))})
        return out

    sessions = Property("QVariantList", _sessions, notify=sessionsChanged)

    def _describe(self, s: Session | None) -> dict:
        if not s:
            return {}
        url = lambda n: QUrl.fromLocalFile(str(s.path / n)).toString()  # noqa: E731
        texts = s.texts
        items = [{**i, "n": n + 1, "audioUrl": url(i["audio"]), "shotUrls": [url(x) for x in i["shots"]],
                  "videoUrls": [url(x) for x in i["videos"] if (s.path / x).is_file()],
                  "text": texts.get(i["audio"], {}).get("text", ""), "heard": texts.get(i["audio"], {}).get("heard", {}).get("text", "")} for n, i in enumerate(s.items)]
        r = s.report or {}
        for b in r.get("bugs", []):
            b["history"] = [{"at": e["at"], "by": e["by"], "text": report.log_text(e)} for e in reversed(b["log"])]
        return {"id": s.path.name, "started": s.meta["started"], "error": s.meta.get("error", ""), "items": items,
                "report": r, "path": str(s.path)}

    viewed = Property("QVariantMap", lambda s: s._describe(s._viewed), notify=viewedChanged)

    # ---------------------------------------------------------------- settings
    @Slot(str, "QVariant")
    def set(self, key: str, value) -> None:
        kind = type(store.DEFAULTS[key])
        value = kind(value)
        if self._settings[key] == value:
            return
        self._settings = {**self._settings, key: value}
        try:
            store.write_json(store.CONFIG, self._settings)
        except OSError as e:
            self.toast.emit(f"Settings could not be saved: {e.strerror}")
        self.settingsChanged.emit()

    def _phrases(self) -> dict[str, str]:
        return store.phrases(self._settings)

    @Slot(str, str, result=str)
    def setPhrase(self, key: str, text: str) -> str:
        """Saves a trigger phrase if it can work, else returns why not."""
        problem = wake.phrase_problem({**self._phrases(), key: text})
        if not problem:
            self.set(f"phrase_{key}", text.strip())
        return problem or ""

    @Slot(str)
    def playSound(self, name: str) -> None:
        if self._settings["chime"]:
            self._sounds[name].setVolume(self._settings["chime_volume"])
            self._sounds[name].play()

    @Slot(str)
    def loadModels(self, agent: str) -> None:
        if self._models[agent]["state"] == "loading":
            return
        self._models = {**self._models, agent: {"state": "loading", "list": [], "error": ""}}
        self.modelsChanged.emit()

        def work():
            try:
                self._event.emit("models", (agent, {"state": "ok", "list": acp.models(agent), "error": ""}))
            except Exception as e:
                self._event.emit("models", (agent, {"state": "error", "list": [], "error": str(e)}))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- hearing
    def _load_ears(self):
        """Models for trigger spotting; runs in a worker thread."""
        from buggybot.transcribe import Reader, Vad
        capture.encoder()  # finds out now, not when something should be filmed
        key = (tuple(self._phrases().values()), self._settings["language"])
        if not self._ears or self._ears[0] != key:
            self._ears = None
            self._ears = (key, Vad(), Reader(self._phrases(), self._settings["language"]))
        return self._ears

    def _open_mic(self, on_data) -> bool:
        self._mic = Mic(self._settings["mic"], self)
        self._mic.data.connect(on_data)
        self._mic.level.connect(self._on_level)
        self._mic.failed.connect(lambda why: self._event.emit("mic_failed", why))
        if self._mic.start():
            return True
        self._close_mic()
        self.toast.emit("No microphone could be opened. Check Settings → Microphone.")
        return False

    def _close_mic(self) -> None:
        if self._mic:
            self._mic.stop()
            self._mic.deleteLater()
            self._mic = None
        self._on_level(0.0)

    def _on_level(self, v: float) -> None:
        self._level = max(v, self._level * 0.8) if v else 0.0
        self.levelChanged.emit()

    @Slot()
    def testPhrases(self) -> None:
        """Settings: listen for four seconds and show what was understood."""
        if self._state != "idle" or self._test["state"] in ("loading", "listening"):
            return
        self._set_test(state="loading", heard="", match="")

        def work():
            try:
                self._load_ears()
                self._event.emit("test_ready", None)
            except Exception as e:
                self._event.emit("test_done", ("", "", f"Speech recognition could not start: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _set_test(self, **kw) -> None:
        self._test = {**self._test, **kw}
        self.testChanged.emit()

    def _run_test(self) -> None:
        chunks: list[bytes] = []
        if self._state != "idle" or not self._open_mic(chunks.append):
            return self._set_test(state="idle")
        self._set_test(state="listening")

        def finish():
            self._close_mic()
            self._set_test(state="loading")
            reader, phrases = self._ears[2], self._phrases()

            def work():
                audio = np.frombuffer(b"".join(chunks), np.int16).astype(np.float32) / 32768
                heard = reader(audio, True) if len(audio) else ""
                m = wake.find(heard, phrases)
                self._event.emit("test_done", (heard, m.key if m else "", ""))
            threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(4000, finish)

    # ---------------------------------------------------------------- session
    def _set_state(self, state: str) -> None:
        self._state = state
        self._tick.start() if state != "idle" else self._tick.stop()
        self.changed.emit()
        self.ticked.emit()

    @Slot()
    def start(self) -> None:
        """A new session, or the paused one again."""
        if self._state not in ("idle", "paused") or self._test["state"] in ("loading", "listening"):
            return
        self._set_state("starting")

        def work():
            try:
                self._load_ears()
                self._event.emit("ready", None)
            except Exception as e:
                traceback.print_exc()
                self._event.emit("start_failed", str(e))
        threading.Thread(target=work, daemon=True).start()

    @Slot(str)
    def resume(self, sid: str) -> None:
        """Go on with a session that was ended or interrupted but has no report yet."""
        if self._test["state"] in ("loading", "listening") or not (s := self._editable(sid)):
            return
        s.meta.pop("error", None)
        self._session, self._viewed = s, None
        self.start()
        self.sessionsChanged.emit()
        self.viewedChanged.emit()

    def _begin(self) -> None:
        new = self._session is None
        if new:
            try:
                self._session = Session.create()
            except OSError as e:
                self.toast.emit(f"The session folder could not be created: {e.strerror}")
                return self._set_state("idle")
        _, vad, reader = self._ears
        s = self._session
        self._listener = Listener(vad, reader, self._phrases(), lambda: s.file("bug", ".wav"),
                                  lambda name, **d: self._event.emit(name, d), silence_s=self._settings["silence"])
        if not self._open_mic(self._listener.feed):
            self._listener = None
            if not new:
                return self._set_state("paused")
            s.delete()
            self._session = None
            return self._set_state("idle")
        self._listener.start()
        self._set_state("waiting")
        self.pill.emit("info", f"Session running. Say “{self._settings['phrase_record'].rstrip('!. ')}”")

    @Slot()
    def pause(self) -> None:
        self._stop_listening("paused")

    @Slot()
    def end(self) -> None:
        self._review() if self._state == "paused" else self._stop_listening("review")

    def _stop_listening(self, then: str) -> None:
        if self._state not in ("waiting", "recording"):
            return
        self._then = then
        self._close_mic()
        self._step, self._step_info = "media", ""
        self._busy_id = self._session.path.name
        self._set_state("processing")
        self._listener.stop()
        if self._video and not self._video.job["timed"]:
            self._video.stop()  # nobody is listening for the stop phrase any more
        self._join([self._listener], "all_heard")

    def _join(self, threads: list, then: str) -> None:
        """`then` arrives after everything those threads have sent."""
        def work():
            for t in threads:
                t.join()
            self._event.emit(then, None)
        threading.Thread(target=work, daemon=True).start()

    def _ev_all_heard(self, _) -> None:
        for job in self._clip_jobs[:]:
            self._cut(job)
        self._join([*self._workers, *([self._video] if self._video else [])], "all_cut")

    def _ev_all_cut(self, _) -> None:
        clips = self._clips
        self.stopClipMode()
        self._join([clips] if clips else [], "drained")

    @Slot()
    def stopRecording(self) -> None:
        if self._listener:
            self._listener.finish_recording()

    @Slot()
    def stopVideo(self) -> None:
        if self._video:
            self._video.stop()

    # ---- events from worker threads, in order ----
    def _on_event(self, name: str, d) -> None:
        getattr(self, f"_ev_{name}")(d)

    def _ev_models(self, d) -> None:
        self._models = {**self._models, d[0]: d[1]}
        self.modelsChanged.emit()

    def _ev_test_ready(self, _) -> None:
        self._run_test()

    def _ev_test_done(self, d) -> None:
        self._set_test(state="error" if d[2] else "done", heard=d[2] or d[0], match=d[1])

    def _ev_ready(self, _) -> None:
        self._begin()

    def _ev_start_failed(self, why) -> None:
        self._set_state("paused" if self._session else "idle")
        self.toast.emit(f"Speech recognition could not start: {why}")

    def _ev_mic_failed(self, why) -> None:
        if self._state in ("waiting", "recording"):
            self.pause()
            self.pill.emit("warn", f"{why}. Session paused.")
        self.endRetake(False)
        self.toast.emit(why)

    def _ev_triggered(self, d) -> None:
        audio = d["path"].name
        if d["new"]:
            self._session.items.append({"audio": audio, "at": datetime.now().strftime("%H:%M"), "key": d["key"],
                                        "window": {}, "shots": [], "videos": [], "notes": [], "seconds": 0})
            self._session.save()
            if self._state == "waiting":
                self._set_state("recording")
        self.playSound("listening")
        now = time.monotonic()
        job = {"audio": audio, "key": d["key"], "seconds": wake.MAX_SECONDS, "timed": False, "done": False,
               "zero": self._listener.recording_start() if self._listener else 0}
        if d["key"] == "screenshot":
            self._take_screenshot(audio)
        if d["key"] == "clip":
            if self._clips:
                job.update(seconds=CLIP_S, until=now, spoken=self._listener.fed if self._listener else 0)
                self._clip_jobs.append(job)
                QTimer.singleShot(CLIP_WAIT_S * 1000, lambda: self._cut(job))
            else:
                self._note(audio, f"No clip: clip mode is off. Say “{self._plain('clipmode')}” first")
        self._ask_window(job)
        self.changed.emit()

    def _plain(self, key: str) -> str:
        return self._settings[f"phrase_{key}"].rstrip("!. ")

    def _ask_window(self, job: dict) -> None:
        job["done"] = False
        self._probe_jobs.append(job)
        self._probe.ask()
        QTimer.singleShot(2000, lambda: self._no_window(job))

    def _note(self, audio: str, text: str) -> None:
        """Something the user should know about one recording."""
        if self._session and (item := self._session.item(audio)):
            item["notes"].append(text)
            self._session.save()
        self.pill.emit("warn", text)
        self.changed.emit()

    def _worker(self, target) -> None:
        t = threading.Thread(target=target, daemon=True)
        self._workers.append(t)
        t.start()

    def _take_screenshot(self, audio: str) -> None:
        path = self._session.file("screenshot", ".png")
        path.touch()  # reserves the name

        def work():
            try:
                path.unlink()
                screenshot(path)
                self._event.emit("shot", (audio, path.name, ""))
            except Exception as e:
                self._event.emit("shot", (audio, "", str(e)))
        self._worker(work)

    def _ev_shot(self, d) -> None:
        audio, name, error = d
        if error:
            return self._note(audio, f"Screenshot failed: {error}")
        if item := self._session.item(audio):
            item["shots"].append(name)
            self._session.save()
        self.changed.emit()

    def _on_window(self, win: dict) -> None:
        job = next((j for j in self._probe_jobs if not j["done"]), None)
        if not job or not self._session:
            return
        job["done"] = True
        self._probe_jobs.remove(job)
        if job["key"] == "follow":
            if self._clips and self._clips_lost and win and win["app"] == self._clips.window["app"]:
                self._refind.stop()
                self._clips.follow(win)
            return
        self._window = win
        if job["key"] == "clipmode":
            return self._start_clip_mode(win)
        item = self._session.item(job["audio"])
        if item and win and not item["window"]:
            item["window"] = {"title": win["title"], "app": win["app"]}
            self._session.save()
        if job["key"] == "video":
            self._film(job, win)
        self.changed.emit()

    def _no_window(self, job: dict) -> None:
        if job["done"]:
            return
        job["done"] = True
        self._probe_jobs.remove(job)
        if job["key"] == "video" and self._session:
            self._note(job["audio"], "Video failed: the desktop did not say which window is focused")
        if job["key"] == "clipmode":
            self.pill.emit("warn", "Clip mode could not start: the desktop did not say which window is focused")

    # ---- clip mode ----
    def _start_clip_mode(self, win: dict) -> None:
        if self._clips or self._state not in ("waiting", "recording"):
            return
        if not win or win["title"] == "BuggyBot":
            return self.pill.emit("warn", "Switch to the window you are testing, then start clip mode again")
        self._clips_lost = False
        # events of an older one must not be taken for this one's
        self._clips = clips = ClipMode(win, store.DATA.parent / "clipmode", lambda what, why: self._event.emit("clipmode", (clips, what, why)))
        clips.start()

    @Slot()
    def stopClipMode(self) -> None:
        self._refind.stop()
        if self._clips:
            self._clips.stop()

    def _ev_clipmode(self, d) -> None:
        clips, what, why = d
        if clips is not self._clips:
            return
        self._clips_lost = what == "lost"
        if what == "on":
            self.playSound("done")
            self.pill.emit("ok", f"Clip mode is on. Say “{self._plain('clip')} 60” to keep the last 60 seconds")
        elif what == "lost":
            self._refind.start()
        elif what == "off":
            self._clips = None
            self._refind.stop()
            if why:
                self.pill.emit("warn", f"Clip mode stopped: {why}")
            elif self._state != "processing":
                self.playSound("done")
                self.pill.emit("info", "Clip mode is off")
        self.changed.emit()

    def _cut(self, job: dict) -> None:
        if job not in self._clip_jobs:
            return  # already cut, because the session was ended
        self._clip_jobs.remove(job)
        clips, audio, path = self._clips, job["audio"], self._session.file("clip", ".mp4")
        if not clips:
            return self._note(audio, "No clip: clip mode was stopped before it was saved")
        path.touch()  # reserves the name

        def work():
            try:
                seconds, end = clips.save(min(job["seconds"], ClipMode.KEEP), job["until"], path)
                # second of the voice recording at which the clip begins: before the voice, so negative
                start = round((job["spoken"] - job["zero"]) / SR - (job["until"] - end) - seconds, 1)
                self._event.emit("clip_saved", (audio, path.name, seconds, start, ""))
            except Exception as e:
                path.unlink(missing_ok=True)
                self._event.emit("clip_saved", (audio, "", 0, 0, str(e) or type(e).__name__))
        self._worker(work)

    def _ev_clip_saved(self, d) -> None:
        audio, name, seconds, start, error = d
        if error:
            return self._note(audio, f"Clip failed: {error}")
        if self._session and (item := self._session.item(audio)):
            item["videos"].append(name)
            item.setdefault("starts", {})[name] = start
            self._session.save()
        if self._state != "processing":
            self.pill.emit("ok", f"Saved the last {int(seconds)} seconds")
        self.changed.emit()

    def _film(self, job: dict, win: dict) -> None:
        audio = job["audio"]
        if self._state == "processing":
            return self._note(audio, "No video: the session was ended first")
        if self._video:
            return self._note(audio, "No second video: one is still being filmed")
        if not win:
            return self._note(audio, "No video: no window was focused")
        path = self._session.file("video", ".mp4")
        ears = self._listener

        def started():  # second of the voice recording at which the video begins
            if ears:
                job["start"] = round((ears.fed - job["zero"]) / SR, 1)
        self._video = Video(win, path, job["seconds"], lambda err: self._event.emit("video_done", (audio, path, err)), started)
        self._video.job = job
        self._video.start()

    def _ev_length(self, d) -> None:
        # the spoken length belongs to what was just asked for, which may not have begun yet
        job = next((j for j in reversed(self._clip_jobs + self._probe_jobs) if j["key"] == d["key"] and j["audio"] == d["path"].name), None)
        if job:
            job.update(seconds=d["seconds"], timed=True)
        elif d["key"] == "video" and self._video and self._video.job["audio"] == d["path"].name:
            self._video.seconds = d["seconds"]
            self._video.job["timed"] = True
        self.changed.emit()

    def _ev_command(self, d) -> None:
        if d["key"] == "clipmode_off":
            if self._clips:
                self.stopClipMode()
            else:
                self.pill.emit("info", "Clip mode is not running")
        elif d["key"] == "clipmode":
            if self._clips:
                self.pill.emit("info", f"Clip mode is already on. To end it, say “{self._plain('clipmode_off')}”")
            else:
                self._ask_window({"key": "clipmode"})
        elif self._video:
            self.playSound("done")
            self._video.stop()
        else:
            self.pill.emit("info", "No video is running")

    def _ev_video_done(self, d) -> None:
        audio, path, error = d
        start = self._video.job.get("start") if self._video else None
        self._video = None
        item = self._session.item(audio) if self._session else None
        kept = path if path.is_file() else path.with_suffix(".mkv")
        if item and kept.is_file():
            item["videos"].append(kept.name)
            if start is not None:
                item.setdefault("starts", {})[kept.name] = start
            self._session.save()
        if error:
            self._note(audio, f"Video: {error}" if kept.is_file() else f"Video failed: {error}")
        elif self._state != "processing":
            self.pill.emit("ok", "Video saved")
        self.changed.emit()

    def _ev_ended(self, d) -> None:
        audio = d["path"].name
        item = self._session.item(audio)
        item["seconds"] = round(d["seconds"], 1)
        filmed = item["videos"] or any(j["audio"] == audio for j in self._clip_jobs) or self._video and self._video.job["audio"] == audio
        if not d["described"] and item["key"] == "record" and not item["shots"] and not filmed:
            self._session.items.remove(item)
            d["path"].unlink(missing_ok=True)
            self.playSound("nothing")
            self.pill.emit("warn", "I didn't hear a description, nothing was saved")
        else:
            self.playSound("done")
            self.pill.emit("ok", "Got it")
        self._session.save()
        if self._state == "recording":
            self._set_state("waiting")
        self.changed.emit()

    # ---------------------------------------------------------------- after the session
    def _ev_drained(self, _) -> None:
        self._listener, self._workers = None, []
        self._probe_jobs.clear()
        self._busy_id = self._step = ""
        if self._then == "review":
            return self._review()
        self._set_state("paused")
        self.pill.emit("info", "Session paused, the microphone is off")

    def _review(self) -> None:
        """The session is over; the user checks the recordings before anything is transcribed or sent."""
        s, self._session = self._session, None
        self._viewed = s if s.items else None
        if not s.items:
            s.delete()
            self.toast.emit("Nothing was recorded in this session")
        self.viewedChanged.emit()
        self._set_state("idle")
        self.sessionsChanged.emit()
        if s.items:
            self.show.emit()

    def _editable(self, sid: str) -> Session | None:
        """Recordings can change until there is a report that refers to them."""
        s = self._find(sid) if self._state == "idle" else None
        return s if s and s.report is None else None

    def _edited(self, s: Session) -> None:
        self._viewed = s
        self.viewedChanged.emit()
        self.sessionsChanged.emit()

    @Slot(str, str, str)
    def removeItem(self, sid: str, audio: str, media: str) -> None:
        if s := self._editable(sid):
            try:
                s.remove_item(audio, media)
            except OSError as e:
                self.toast.emit(f"Could not delete: {e.strerror}")
            self._edited(s)

    @Slot(str, str)
    def retake(self, sid: str, audio: str) -> None:
        """Speak one recording again. The old one stays until endRetake(True)."""
        s = self._editable(sid)
        if not s or not s.item(audio) or self._test["state"] in ("loading", "listening"):
            return
        path = s.path / "retake.wav"
        try:
            w = wave.open(str(path), "wb")
        except OSError as e:
            return self.toast.emit(f"Could not record: {e.strerror}")
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        self._retake = {"session": s, "audio": audio, "path": path, "wav": w, "frames": 0}
        if self._open_mic(self._on_retake):
            self._set_state("retake")
        else:
            self.endRetake(False)

    def _on_retake(self, pcm: bytes) -> None:
        if r := self._retake:
            r["wav"].writeframes(pcm)
            r["frames"] += len(pcm) // 2

    @Slot(bool)
    def endRetake(self, use: bool) -> None:
        r, s = self._retake, self._retake and self._retake["session"]
        if not r:
            return
        self._close_mic()
        self._retake = None
        r["wav"].close()
        seconds = r["frames"] / SR
        try:
            if use and seconds >= 1:
                s.replace_audio(r["audio"], r["path"], seconds)
            elif use:
                self.toast.emit("That was too short. The old recording was kept.")
            r["path"].unlink(missing_ok=True)
        except OSError as e:
            self.toast.emit(f"Could not save the new recording: {e.strerror}")
        self._set_state("idle")
        self._edited(s)

    def _process(self, s: Session) -> None:
        self._busy_id = s.path.name
        self._viewed = s
        self._step, self._step_info = "transcribe", ""
        s.meta.pop("error", None)
        s.save()
        self._set_state("processing")
        self.viewedChanged.emit()
        self.sessionsChanged.emit()
        self._ears = None  # make room on the GPU for the large model
        settings = dict(self._settings)

        def work():
            try:
                texts = s.texts
                todo = [(n, i["audio"]) for n, i in enumerate(s.items, 1) if i["audio"] not in texts]
                if todo:
                    from buggybot.transcribe import Transcriber
                    tr = Transcriber(settings["language"], settings["notes"])
                    try:
                        for n, audio in todo:
                            self._event.emit("step", ("transcribe", f"{n} of {len(s.items)}"))
                            texts[audio] = tr(s.path / audio)
                            s.save_texts(texts)
                    finally:
                        tr.close()
                self._event.emit("step", ("write", acp.AGENTS[settings["agent"]]["name"]))
                report.write_report(s, [texts[i["audio"]] for i in s.items], settings)
                self._event.emit("processed", (s, ""))
            except Exception as e:
                traceback.print_exc()
                self._event.emit("processed", (s, str(e) or type(e).__name__))
        threading.Thread(target=work, daemon=True).start()

    def _ev_step(self, d) -> None:
        self._step, self._step_info = d
        self.changed.emit()
        self.viewedChanged.emit()

    def _ev_processed(self, d) -> None:
        s, error = d
        if error:
            s.meta["error"] = error
            s.save()
        self._busy_id = self._step = self._step_info = ""
        self._set_state("idle")
        self.sessionsChanged.emit()
        self.viewedChanged.emit()
        if error:
            self.pill.emit("warn", "The report could not be written. Your recordings are safe.")
        else:
            self.pill.emit("ok", "Your bug report is ready")

    # ---------------------------------------------------------------- past sessions
    def _find(self, sid: str) -> Session | None:
        return next((s for s in Session.all() if s.path.name == sid), None)

    @Slot(str)
    def view(self, sid: str) -> None:
        if not (self._viewed and self._viewed.path.name == sid == self._busy_id):
            self._viewed = self._find(sid)
        self.viewedChanged.emit()

    @Slot(str)
    def write(self, sid: str) -> None:
        """Create the report, or write it again; an existing transcript is reused."""
        if self._state == "idle" and (s := self._find(sid)) and s.items:
            self._process(s)

    @Slot(str)
    def remove(self, sid: str) -> None:
        if sid != self._busy_id and (s := self._find(sid)):
            try:
                s.delete()
            except OSError as e:
                self.toast.emit(f"Could not delete: {e.strerror}")
            self._viewed = None
            self.sessionsChanged.emit()
            self.viewedChanged.emit()

    def _watch(self) -> None:
        want = {str(s.path) for s in Session.all() if s.report} | {str(store.DATA)}
        have = set(self._reports.directories())
        if gone := have - want:
            self._reports.removePaths(list(gone))
        if new := [p for p in want - have if os.path.isdir(p)]:
            self._reports.addPaths(new)

    def _reports_changed(self) -> None:
        self.sessionsChanged.emit()
        if self._viewed and self._viewed.report:
            self.viewedChanged.emit()

    @Slot(str, str, str)
    def setStatus(self, sid: str, bug: str, status: str) -> None:
        self._edit_bug(sid, bug, status=status)

    @Slot(str, str)
    def restoreBug(self, sid: str, bug: str) -> None:
        self._edit_bug(sid, bug, restore=True)

    @Slot(str, str)
    def hear(self, sid: str, bug: str) -> None:
        """Send the voice recordings of one bug to Gemini. The answer appears with the bug, for the user and for agents."""
        s = self._find(sid)
        b = next((b for b in ((s and s.report) or {}).get("bugs", []) if b["id"] == bug), None)
        if self._hearing or sid == self._busy_id or not b:
            return
        self._hearing, settings = bug, dict(self._settings)
        self.hearingChanged.emit()

        def work():
            try:
                for n in b["recordings"]:
                    report.hear(s, s.items[n - 1]["audio"], settings)
                self._event.emit("heard", "")
            except Exception as e:
                traceback.print_exc()
                self._event.emit("heard", str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True).start()

    def _ev_heard(self, error) -> None:
        self._hearing = ""
        self.hearingChanged.emit()
        if error:
            self.toast.emit(error)
        self._reports_changed()

    def _edit_bug(self, sid: str, bug: str, **kw) -> None:
        if sid == self._busy_id or not (s := self._find(sid)):
            return
        try:
            report.edit_bug(s, bug, "You", **kw)
        except KeyError:
            self.toast.emit("This report was just changed. Please look again.")
        except OSError as e:
            self.toast.emit(f"Could not save: {e.strerror}")
        self._reports_changed()

    @Slot(str)
    def copyMarkdown(self, sid: str) -> None:
        if (s := self._find(sid)) and (s.path / "report.md").is_file():
            QGuiApplication.clipboard().setText((s.path / "report.md").read_text(encoding="utf-8"))
            self.toast.emit("Report copied as Markdown")

    @Slot(str)
    def open(self, url: str) -> None:
        """A session's folder (by id) or one of its files (by URL)."""
        QDesktopServices.openUrl(QUrl(url) if url.startswith("file:") else QUrl.fromLocalFile(str(store.DATA / url)))

    def shutdown(self) -> None:
        """Quit during a session: keep everything recorded so far; it can be finished from the sidebar later."""
        self.endRetake(False)
        self._close_mic()
        if self._listener:
            self._listener.stop()
            self._listener.join(3)
        QCoreApplication.sendPostedEvents(self)
        for job in self._clip_jobs[:]:
            self._cut(job)
        for w in self._workers:
            w.join(10)
        if self._video:
            self._video.stop()
            self._video.join(10)
        if self._clips:
            self.stopClipMode()
            self._clips.join(10)
        QCoreApplication.sendPostedEvents(self)  # what those threads reported last: length, video file
        if self._session:
            self._session.save() if self._session.items else self._session.delete()


class Tray(QSystemTrayIcon):
    def __init__(self, app: App, parent):
        super().__init__(parent)
        self.app = app
        self.icons = {n: QIcon(str(ASSETS / f"tray-{n}.svg")) for n in ("idle", "on")}
        menu = QMenu()
        self.toggle = QAction("Start session", menu, triggered=lambda: app.start() if app.state == "idle" else app.end())
        menu.addAction(self.toggle)
        self.pause = QAction("Pause session", menu, triggered=lambda: app.start() if app.state == "paused" else app.pause())
        menu.addAction(self.pause)
        menu.addAction("Open BuggyBot", app.show.emit)
        menu.addSeparator()
        menu.addAction("Quit", QApplication.quit)
        self.menu = menu  # Qt does not take ownership
        self.setContextMenu(menu)
        self.activated.connect(lambda why: why == self.ActivationReason.Trigger and app.show.emit())
        app.changed.connect(self.refresh)
        self.last = None
        self.refresh()

    def refresh(self) -> None:
        st = self.app.state
        if st == self.last:
            return
        self.last = st
        live = st in ("waiting", "recording")
        self.setIcon(self.icons["on" if live else "idle"])
        open_ = live or st == "paused"
        self.toggle.setText("End session" if open_ else "Start session")
        self.toggle.setEnabled(open_ or st == "idle")
        self.pause.setText("Continue session" if st == "paused" else "Pause session")
        self.pause.setVisible(open_)
        self.setToolTip("BuggyBot: " + {"idle": "no session", "starting": "getting ready", "waiting": "listening for your triggers",
                                        "recording": "recording", "paused": "paused", "retake": "recording again",
                                        "processing": "busy"}[st])


def main() -> None:
    # Wayland does not let an app place a small always-on-top window, XWayland does.
    if os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "xdgdesktopportal")  # light/dark preference
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    qt = QApplication(sys.argv)
    qt.setApplicationName("BuggyBot")
    qt.setDesktopFileName("buggybot")
    qt.setWindowIcon(QIcon(str(ASSETS / "buggybot.svg")))
    qt.setQuitOnLastWindowClosed(False)

    # a second start only raises the window of the first
    name = f"buggybot-{os.getuid()}"
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(300):
        return
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(name)

    shutil.rmtree(store.DATA.parent / "clipmode", ignore_errors=True)  # left over from a crash
    app = App()
    server.newConnection.connect(lambda: (server.nextPendingConnection().deleteLater(), app.show.emit()))
    tray = Tray(app, qt)
    tray.show()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("app", app)
    engine.rootContext().setContextProperty("trayAvailable", QSystemTrayIcon.isSystemTrayAvailable())
    engine.load(HERE / "qml/Main.qml")
    if not engine.rootObjects():
        sys.exit("BuggyBot: the window could not be loaded")
    signal.signal(signal.SIGINT, lambda *_: qt.quit())
    signal.signal(signal.SIGTERM, lambda *_: qt.quit())
    pulse = QTimer(interval=300)  # lets Python see signals while Qt runs
    pulse.timeout.connect(lambda: None)
    pulse.start()
    qt.aboutToQuit.connect(app.shutdown)
    code = qt.exec()
    del engine
    os._exit(code)  # worker threads may sit in native code that cannot be interrupted


if __name__ == "__main__":
    main()
