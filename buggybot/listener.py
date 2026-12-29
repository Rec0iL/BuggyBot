"""The ear: finds speech, spots trigger phrases and writes one WAV per bug description.

Pure logic with the models injected (`vad`, `read(audio, hint)`), so it is testable without a microphone or GPU.
"""
from __future__ import annotations

import queue
import threading
import wave
from collections import deque
from pathlib import Path

import numpy as np

from buggybot import wake

SR = 16000
FRAME = 512                 # Silero's fixed input size, 32 ms
FPS = SR / FRAME
KEEP_S = 15                 # audio kept in memory
WINDOW_S = 4                # how far back a trigger is looked for
SPEECH_ON, SPEECH_OFF = 0.5, 0.35
JOIN_S = 1.5                # after a shorter one the phrase may go on: "BuggyBot ... clip 60"
HANG_S = 0.35               # a pause this long ends an utterance
LONGER_S = 1.2              # time to finish a phrase that begins like a shorter one
MAX_CLIP_S = 600


class Listener(threading.Thread):
    """Feed 16 kHz mono int16 via `feed`; `emit(name, **data)` is called from this thread.

    Events: triggered(key, path, new), length(key, path, seconds), ended(path, described, seconds)
    command(key): stop_video, clipmode, clipmode_off
    `path` is the recording a trigger belongs to; new=False when it was said during a running recording.
    """

    def __init__(self, vad, read, phrases: dict[str, str], next_path, emit, silence_s: float = 2.0, think_s: float = 6.0):
        super().__init__(daemon=True, name="listener")
        self.vad, self.read, self.phrases, self.next_path, self.emit = vad, read, phrases, next_path, emit
        self.silence, self.think = int(silence_s * FPS), int(think_s * FPS)
        self.q: queue.Queue = queue.Queue()
        self._rest = np.zeros(0, np.int16)
        self.fed = 0            # samples received so far
        self._buf: deque = deque(maxlen=int(KEEP_S * FPS))
        self.n = 0              # frames seen so far
        self._speech = False
        self._speech_start = self._quiet = self._last_scan = 0
        self._maybe_since = 0   # when a phrase was first heard that may become a longer one
        self._floor = 0         # never look for triggers before this frame
        self._wav: wave.Wave_write | None = None
        self._path: Path | None = None
        self._clip_start = self._trigger_at = self._last_voice = 0
        self._described = False
        self._length_key = ""
        self._length_from: int | None = None  # where a video or clip phrase began, while its number may still follow

    # ---- thread side ----
    def feed(self, pcm: bytes) -> None:
        self.fed += len(pcm) // 2
        self.q.put(pcm)

    def recording_start(self) -> int:
        """Where the current recording begins, counted like `fed`."""
        return self._clip_start * FRAME

    def finish_recording(self) -> None:
        self.q.put("finish")

    def stop(self) -> None:
        self.q.put(None)

    def run(self) -> None:
        while (item := self.q.get()) is not None:
            if isinstance(item, str):
                self._end()
            else:
                self.process(np.frombuffer(item, np.int16))
        self._end()

    # ---- logic ----
    def process(self, pcm: np.ndarray) -> None:
        self._rest = np.concatenate([self._rest, pcm])
        while len(self._rest) >= FRAME:
            f, self._rest = self._rest[:FRAME].copy(), self._rest[FRAME:]
            self._frame(f)

    def _audio(self, start: int) -> np.ndarray:
        frames = list(self._buf)[max(0, start - (self.n - len(self._buf))):]
        return np.concatenate(frames).astype(np.float32) / 32768 if frames else np.zeros(0, np.float32)

    def _frame(self, f: np.ndarray) -> None:
        p = self.vad(f.astype(np.float32) / 32768)
        self._buf.append(f)
        self.n += 1
        if self._wav:
            self._wav.writeframes(f.tobytes())  # updates the header each time, so a crash keeps the audio
        ended = False
        if p >= SPEECH_ON or (self._speech and p >= SPEECH_OFF):
            self._quiet = 0
            if not self._speech:
                self._speech = True
                if self.n - self._last_voice > JOIN_S * FPS:
                    self._speech_start = self.n
                self._last_scan = self.n
            self._last_voice = self.n
        elif self._speech:
            self._quiet += 1
            if self._quiet >= HANG_S * FPS:
                self._speech, ended = False, True

        due = self.n - self._last_scan >= (1.5 if self._wav else 0.5) * FPS
        behind = self.q.qsize() > 10  # on a slow machine only look at the end of each utterance
        if ended or (self._speech and due and not behind):
            self._scan(ended)
        if self._wav:
            idle = self.n - max(self._last_voice, self._trigger_at)
            if idle >= (self.silence if self._described else self.think) or self.n - self._clip_start > MAX_CLIP_S * FPS:
                self._end()

    def _scan(self, ended: bool) -> None:
        self._last_scan = self.n
        # 0.3 s run-up: voice detection reacts slightly late
        start = max(self._speech_start - int(0.3 * FPS), self.n - int(WINDOW_S * FPS), self._floor, 0)
        audio = self._audio(start)
        # "Hey BuggyBot" during a recording changes nothing
        phrases = {k: p for k, p in self.phrases.items() if not (self._wav and k == "record")}
        m = wake.find(self.read(audio, True), phrases)
        # "BuggyBot, clip" may still become "clip mode", so wait for a pause, or until that would have been said
        if m and not ended and wake.unfinished(m.key, phrases):
            self._maybe_since = self._maybe_since or self.n
            if self.n - self._maybe_since < LONGER_S * FPS:
                m = None
        if m or ended:
            self._maybe_since = 0
        # The model is told the phrases, so it tends to hear them in "ah, bugger" too. A second, unbiased
        # reading has to agree roughly.
        if m and not wake.agrees(self.read(audio, False), m, phrases):
            m = None
        if m and m.key in wake.COMMANDS:
            self._floor = self.n
            self.emit("command", key=m.key)
        elif m:
            self._trigger(m.key, start)
        if self._wav:
            self._follow_up(ended)

    def _trigger(self, key: str, start: int) -> None:
        new = self._wav is None
        if new:
            self._path = self.next_path()
            w = wave.open(str(self._path), "wb")
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes((self._audio(start) * 32768).astype(np.int16).tobytes())
            self._wav, self._clip_start, self._described = w, start, False
        self._trigger_at = self.n
        self._floor = self.n
        if key in wake.TIMED:
            self._length_from, self._length_key = start, key
        self.emit("triggered", key=key, path=self._path, new=new)

    def _follow_up(self, ended: bool) -> None:
        """Catch the spoken length, and notice when the actual description has begun."""
        if self._length_from is not None:
            _, secs = wake.after_phrase(self.read(self._audio(self._length_from), True), self.phrases)
            if secs:
                self.emit("length", key=self._length_key, path=self._path, seconds=secs)
            # once a few seconds have passed the number is final (or was never said)
            if self.n - self._trigger_at > 3 * FPS or (ended and secs):
                self._length_from = None
        if not self._described:
            text, _ = wake.after_phrase(self.read(self._audio(self._clip_start), True), self.phrases)
            self._described = self.n - self._clip_start > 10 * FPS or len(wake._TOKEN.findall(text)) >= 2

    def _end(self) -> None:
        if not self._wav:
            return
        self._wav.close()
        self._wav = None
        self._length_from = None
        self._floor = self.n
        self.emit("ended", path=self._path, described=self._described, seconds=(self.n - self._clip_start) / FPS)
