"""Local speech recognition (faster-whisper) and voice detection (Silero)."""
from __future__ import annotations

import ctypes
import gc
import glob
import importlib.util
import os
import wave

import numpy as np

UNSURE = 0.5  # words below this probability are marked for the AI


def _try_load(path: str) -> bool:
    try:
        ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
        return True
    except OSError:
        return False


def _load_cuda_libs() -> None:
    """Make the pip-wheel CUDA libs visible to ctranslate2 (it dlopens them; LD_LIBRARY_PATH is too late)."""
    spec = importlib.util.find_spec("nvidia")
    roots = list(spec.submodule_search_locations or []) if spec else []
    # cublasLt before cublas; cudnn sub-libs may need each other, so retry failures once
    pending = []
    for pat in ("libcublasLt.so.12", "libcublas.so.12", "libcudnn*.so.9"):
        for r in roots:
            pending += sorted(glob.glob(os.path.join(r, "*", "lib", pat)))
    for _ in range(2):
        pending = [p for p in pending if not _try_load(p)]


def load_whisper(gpu_model: str, cpu_model: str):
    """GPU if it works, else CPU with a lighter model. Downloads a model on its first use."""
    from faster_whisper import WhisperModel
    _load_cuda_libs()
    try:
        m = WhisperModel(gpu_model, device="cuda", compute_type="float16")
        list(m.transcribe(np.zeros(16000, np.float32), language="en")[0])  # missing CUDA libs only show up here
        return m
    except (RuntimeError, ValueError):
        return WhisperModel(cpu_model, device="cpu", compute_type="int8")


class Vad:
    """Silero speech probability per 512-sample frame, keeping state between frames."""

    def __init__(self):
        from faster_whisper.vad import get_vad_model
        self._run = get_vad_model().session.run
        self._h = self._c = np.zeros((1, 1, 128), np.float32)
        self._ctx = np.zeros(64, np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        x = np.concatenate([self._ctx, frame])[None]
        out, self._h, self._c = self._run(None, {"input": x, "h": self._h, "c": self._c})
        self._ctx = frame[-64:]
        return float(np.squeeze(out))


class Reader:
    """Quick, rough reading of a few seconds of audio for trigger spotting."""

    def __init__(self, phrases: dict[str, str], language: str):
        self._m = load_whisper("small", "base")
        self._hot = ", ".join(phrases.values())
        self._lang = language if language != "auto" else "en"

    def __call__(self, audio: np.ndarray, hint: bool) -> str:
        segs, _ = self._m.transcribe(audio, language=self._lang, beam_size=1, temperature=0,
                                     hotwords=self._hot if hint else None,
                                     without_timestamps=True, condition_on_previous_text=False,
                                     max_new_tokens=64)  # with the phrases as a hint it sometimes repeats them endlessly
        return " ".join(s.text.strip() for s in segs)


class Transcriber:
    """Careful transcription after the session."""

    def __init__(self, language: str, notes: str = ""):
        self._m = load_whisper("large-v3", "small")
        self._lang = None if language == "auto" else language
        self._hot = notes[:300] or None

    def __call__(self, path, start: float = 0, end: float | None = None, hints: str | None = None) -> dict:
        # read here, not by faster-whisper: its PyAV fails under non-English locales ('ascii' codec can't decode ...)
        with wave.open(str(path)) as w:
            rate = w.getframerate()
            w.setpos(min(int(start * rate), w.getnframes()))
            n = w.getnframes() if end is None else max(0, int((end - start) * rate))
            audio = np.frombuffer(w.readframes(n), np.int16).astype(np.float32) / 32768
        segs, info = self._m.transcribe(audio, language=self._lang, beam_size=5, word_timestamps=True,
                                        vad_filter=True, condition_on_previous_text=False,
                                        hotwords=self._hot if hints is None else hints[:300] or None)
        text = marked = ""
        words = []
        for s in segs:
            text += s.text
            marked += "".join(f"{w.word}[?]" if w.probability < UNSURE else w.word for w in s.words or []) or s.text
            words += [(round(float(start + w.start), 2), w.word.strip(), round(float(w.probability), 2)) for w in s.words or []]
        return {"text": text.strip(), "marked": marked.strip(), "language": info.language, "words": words}

    def close(self) -> None:
        self._m = None
        gc.collect()  # frees the GPU memory
