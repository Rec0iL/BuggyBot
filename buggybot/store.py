"""Settings and session folders. Everything is plain files the user can open."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "BuggyBot/settings.json"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "BuggyBot/sessions"

DEFAULTS = {
    "phrase_record": "Hey BuggyBot!", "phrase_screenshot": "BuggyBot, Screenshot!", "phrase_video": "BuggyBot, Video!",
    "phrase_stop_video": "BuggyBot, Stop video!", "phrase_clipmode": "BuggyBot, Clip mode!", "phrase_clip": "BuggyBot, Clip!",
    "phrase_clipmode_off": "BuggyBot, Shutdown clip mode!", "silence": 2.0, "mic": "", "chime": True, "chime_volume": 0.6,
    "language": "auto", "report_language": "English", "agent": "claude", "model_claude": "", "model_agy": "",
    "send_images": True, "notes": "", "theme": "auto",
}


def phrases(settings: dict) -> dict[str, str]:
    """Trigger phrases by what they do."""
    return {k.removeprefix("phrase_"): v for k, v in settings.items() if k.startswith("phrase_")}


def write_json(path: Path, data) -> None:
    """Atomic, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_settings() -> dict:
    saved = read_json(CONFIG, {})
    saved = saved if isinstance(saved, dict) else {}
    return {k: saved[k] if type(saved.get(k)) is type(v) else v for k, v in DEFAULTS.items()}


@contextmanager
def locked():
    """The app and any number of agents may change reports at the same time."""
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA.parent / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


class Session:
    """One folder: session.json, bug-NN.wav, media, transcript.json, report.json, report.md."""

    def __init__(self, path: Path):
        self.path = path
        self.meta = read_json(path / "session.json", None) or {"started": path.name, "items": []}

    @classmethod
    def create(cls) -> "Session":
        now = datetime.now()
        path = DATA / now.strftime("%Y-%m-%d_%H-%M-%S")
        path.mkdir(parents=True)
        s = cls(path)
        s.meta = {"started": now.isoformat(timespec="seconds"), "items": []}
        s.save()
        return s

    @classmethod
    def all(cls) -> list["Session"]:
        return [cls(p) for p in sorted(DATA.glob("*/"), reverse=True) if (p / "session.json").is_file()]

    def save(self) -> None:
        write_json(self.path / "session.json", self.meta)

    @property
    def items(self) -> list[dict]:
        return self.meta["items"]

    def item(self, audio: str) -> dict | None:
        return next((i for i in self.items if i["audio"] == audio), None)

    def file(self, stem: str, ext: str) -> Path:
        """Next free name, e.g. screenshot-03.png."""
        used = [int(m[1]) for p in self.path.iterdir() if (m := re.match(rf"{stem}-(\d+)\.", p.name))]
        return self.path / f"{stem}-{max(used, default=0) + 1:02d}{ext}"

    @property
    def report(self) -> dict | None:
        r = read_json(self.path / "report.json")
        for n, b in enumerate(r["bugs"] if r else []):  # reports from before there was a status
            b.setdefault("id", hashlib.sha1(json.dumps([self.path.name, n, b["title"], b["actual"]]).encode()).hexdigest()[:8])
            b.setdefault("status", "open")
            b.setdefault("log", [])
            b.setdefault("original", {})
        return r

    @property
    def texts(self) -> dict[str, dict]:
        """Transcripts by audio file name. Files from older versions have no names, there the order counts."""
        names = [i["audio"] for i in self.items]
        done = (read_json(self.path / "transcript.json") or {}).get("items", [])
        return {t.get("audio") or (names[n] if n < len(names) else ""): t for n, t in enumerate(done)}

    def save_texts(self, texts: dict[str, dict]) -> None:
        write_json(self.path / "transcript.json", {"items": [{**t, "audio": a} for a, t in texts.items()]})

    def _forget_text(self, audio: str) -> None:
        if texts := self.texts:
            texts.pop(audio, None)
            self.save_texts(texts)

    def remove_item(self, audio: str, media: str = "") -> None:
        """Delete one recording with everything belonging to it, or only one of its pictures or videos."""
        item = self.item(audio)
        if not item:
            return
        if media:
            kind = next((k for k in ("shots", "videos") if media in item[k]), None)
            if not kind:
                return
            item[kind].remove(media)
            gone = [media]
        else:
            self._forget_text(audio)  # first: the file name may be used again
            self.items.remove(item)
            gone = [audio, *item["shots"], *item["videos"]]
        self.save()
        for name in gone:
            (self.path / name).unlink(missing_ok=True)

    def replace_audio(self, audio: str, new: Path, seconds: float) -> None:
        item = self.item(audio)
        self._forget_text(audio)
        name = self.file("bug", ".wav")
        new.rename(name)
        item.update(audio=name.name, seconds=round(seconds, 1))
        item.pop("starts", None)  # the videos no longer match the voice
        self.save()
        (self.path / audio).unlink(missing_ok=True)

    def delete(self) -> None:
        if self.path.parent != DATA:
            raise ValueError(f"not a session folder: {self.path}")
        with locked():
            shutil.rmtree(self.path)
