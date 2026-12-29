"""State machine tests: 'audio' whose sample value is an index into the words being said."""
import wave

import numpy as np
import pytest

from buggybot import store
from buggybot.listener import FPS, FRAME, Listener

P = store.phrases(store.DEFAULTS)


class Rig:
    def __init__(self, tmp_path, plain=lambda t: t):
        self.words, self.events, n = [""], [], iter(range(99))

        def read(audio, hint):
            ids = [i for i in dict.fromkeys((audio * 32768).round().astype(int).tolist()) if i]
            text = " ".join(self.words[i] for i in ids)
            return text if hint else plain(text)

        self.l = Listener(lambda f: float(f[0] > 0), read, P, lambda: tmp_path / f"{next(n)}.wav",
                          lambda name, **d: self.events.append((name, d)))

    def say(self, text, seconds_per_word=0.4):
        for w in text.split():
            self.words.append(w)
            self._put(len(self.words) - 1, seconds_per_word)

    def quiet(self, seconds):
        self._put(0, seconds)

    def _put(self, value, seconds):
        self.l.process(np.full(round(seconds * FPS) * FRAME, value, np.int16))

    def get(self, name):
        return [d for n, d in self.events if n == name]


def test_pause_after_trigger_then_description(tmp_path):
    r = Rig(tmp_path)
    r.quiet(3); r.say("so what is this"); r.quiet(2)
    assert not r.get("triggered")
    r.say("Hey BuggyBot"); r.quiet(4)  # thinking is allowed to take longer than the normal silence
    assert not r.get("ended")
    r.say("the save button does nothing"); r.quiet(1); r.say("at all"); r.quiet(1.5)
    assert not r.get("ended")
    r.quiet(1)
    (e,) = r.get("ended")
    assert e["described"]
    with wave.open(str(e["path"])) as w:
        data = np.frombuffer(w.readframes(10**9), np.int16)
    assert {r.words[i] for i in set(data.tolist()) if i} >= {"Hey", "BuggyBot", "the", "save", "at", "all"}


def test_same_breath(tmp_path):
    r = Rig(tmp_path)
    r.say("Hey BuggyBot the export crashes"); r.quiet(2.5)
    assert len(r.get("triggered")) == 1 and r.get("ended")[0]["described"]


def test_trigger_without_description(tmp_path):
    r = Rig(tmp_path)
    r.say("Hey BuggyBot"); r.quiet(5)
    assert not r.get("ended")
    r.quiet(2)
    assert r.get("ended")[0]["described"] is False
    r.say("Hey BuggyBot again it broke"); r.quiet(3)
    assert len(r.get("triggered")) == 2 and r.get("ended")[1]["described"]


def test_screenshot_during_recording(tmp_path):
    r = Rig(tmp_path)
    r.say("Hey BuggyBot this dialog is wrong"); r.quiet(1); r.say("BuggyBot screenshot"); r.quiet(1)
    a, b = r.get("triggered")
    assert (a["key"], a["new"], b["key"], b["new"]) == ("record", True, "screenshot", False) and a["path"] == b["path"]


def test_clip_length_spoken_after_the_phrase_was_already_spotted(tmp_path):
    r = Rig(tmp_path)
    r.say("BuggyBot clip"); r.quiet(0.1); r.say("45"); r.quiet(1); r.say("the list flickers"); r.quiet(3)
    assert [d["key"] for d in r.get("triggered")] == ["clip"]
    assert r.get("length")[-1]["seconds"] == 45 and r.get("ended")[0]["described"]


def test_open_ended_video_is_stopped_by_voice(tmp_path):
    r = Rig(tmp_path)
    r.say("BuggyBot video"); r.quiet(1); r.say("the list flickers"); r.quiet(3)
    assert not r.get("length") and len(r.get("ended")) == 1
    r.quiet(20); r.say("BuggyBot stop video"); r.quiet(3)
    assert len(r.get("command")) == 1 and len(r.get("triggered")) == 1


def test_video_can_be_stopped_while_describing(tmp_path):
    r = Rig(tmp_path)
    r.say("BuggyBot video the list flickers"); r.quiet(1); r.say("BuggyBot stop video"); r.quiet(1); r.say("and it is slow"); r.quiet(1)
    assert len(r.get("command")) == 1 and not r.get("ended")


@pytest.mark.parametrize("pause", [0, 0.2])
def test_clip_mode_is_not_taken_for_clip(tmp_path, pause):
    r = Rig(tmp_path)
    r.say("BuggyBot clip", 0.7); r.quiet(pause); r.say("mode", 0.7); r.quiet(5)
    assert r.get("command") == [{"key": "clipmode"}] and not r.get("triggered")
    r.say("BuggyBot shutdown clip mode"); r.quiet(5)
    assert [c["key"] for c in r.get("command")] == ["clipmode", "clipmode_off"] and not r.get("triggered")


def test_pause_inside_a_phrase(tmp_path):
    r = Rig(tmp_path)
    r.quiet(2); r.say("BuggyBot"); r.quiet(0.7); r.say("screenshot"); r.quiet(1); r.say("the menu overlaps"); r.quiet(3)
    assert [d["key"] for d in r.get("triggered")] == ["screenshot"] and r.get("ended")[0]["described"]


def test_clip_with_length_in_one_breath(tmp_path):
    r = Rig(tmp_path)
    r.say("BuggyBot clip 60 the duck fell through the floor"); r.quiet(3)
    assert [d["key"] for d in r.get("triggered")] == ["clip"] and r.get("ended")[0]["described"]
    assert (r.get("length")[-1]["key"], r.get("length")[-1]["seconds"]) == ("clip", 60)


def test_unbiased_reading_vetoes(tmp_path):
    r = Rig(tmp_path, plain=lambda t: "Pass the salt.")
    r.say("Hey BuggyBot"); r.quiet(3)
    assert not r.get("triggered")


def test_stop_keeps_the_running_recording(tmp_path):
    r = Rig(tmp_path)
    r.say("Hey BuggyBot it crashed"); r.l._end()
    assert r.get("ended")[0]["path"].stat().st_size > 1000
