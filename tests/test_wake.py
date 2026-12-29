import pytest

from buggybot import store, wake

P = store.phrases(store.DEFAULTS)
OLD = {**P, "clip": "Clip, BuggyBot!", "screenshot": "Screenshot, BuggyBot!"}  # the other word order works too


@pytest.mark.parametrize("text,key", [
    ("Hey BuggyBot!", "record"), ("hey buggy bot the menu is gone", "record"), ("Okay so. Hey, Bugibot.", "record"),
    ("Hey Baggy Bot", "record"), ("buggy bot screen shot", "screenshot"), ("BuggyBot, Screenshot.", "screenshot"),
    ("BuggyBot, video!", "video"), ("Buggy Bot video 30", "video"), ("Bugi bot, Video, thirty", "video"),
    ("BuggyBot, stop video!", "stop_video"), ("buggy bot stopp video", "stop_video"), ("BuggyBot, stop the video", "stop_video"),
    ("BuggyBot, clip!", "clip"), ("Buggy Bot, clip 60", "clip"), ("Bagibot klip sixty", "clip"), ("BuggyBot clips 60", "clip"),
    ("BuggyBot, clip mode!", "clipmode"), ("buggy bot clipmode", "clipmode"), ("Bugibot, clip mod", "clipmode"),
    ("BuggyBot, shutdown clip mode!", "clipmode_off"), ("Buggy Bot, shut down clip mode", "clipmode_off"), ("BuggyBot shut down the clipmode", "clipmode_off"),
    ("Hey BuggyBot, it broke. BuggyBot, screenshot!", "record"),
    ("the buggy was parked behind the bottle shop", None), ("BuggyBot", None), ("Okay BuggyBot is running", None),
    ("the video shows BuggyBot and more", None), ("clip mode is nice", None), ("shut down the machine", None),
    ("let me clip that and send it to Bob", None), ("hey buddy", None), ("", None),
])
def test_find(text, key):
    m = wake.find(text, P)
    assert (m and m.key) == key


def test_other_word_order():
    assert wake.find("Clip, BuggyBot, thirty", OLD).key == "clip" and wake.find("Screen shot, buggy bot", OLD).key == "screenshot"


def test_a_longer_phrase_may_still_follow():
    assert [k for k in P if wake.unfinished(k, P)] == ["clip"]


@pytest.mark.parametrize("first,second,ok", [
    ("BuggyBot, clip!", "buggy butt", False), ("BuggyBot, clip!", "buggy bot video", False), ("BuggyBot, clip!", "bugger clip", True),
    ("BuggyBot, clip mode!", "buggy mutt clip mode", True), ("Hey BuggyBot!", "hey buddy but", True), ("Hey BuggyBot!", "pass the salt", False),
])
def test_second_reading(first, second, ok):
    assert wake.agrees(second, wake.find(first, P), P) == ok


@pytest.mark.parametrize("text,secs,rest", [
    ("BuggyBot clip 30! The list flickers", 30, "The list flickers"),
    ("BuggyBot, clip, thirty seconds, it flickers", 30, "it flickers"),
    ("BuggyBot clip dreißig Sekunden", 30, ""), ("BuggyBot clip fünfundvierzig", 45, ""),
    ("BuggyBot clip twenty five", 25, ""), ("BuggyBot clip for 2 minutes", 120, ""), ("BuggyBot clip 45s", 45, ""),
    ("BuggyBot clip 9999", wake.MAX_SECONDS, ""), ("BuggyBot clip 0", None, "0"),
    ("BuggyBot clip, two buttons overlap", None, "two buttons overlap"), ("BuggyBot clip", None, ""),
])
def test_clip_length(text, secs, rest):
    assert wake.after_phrase(text, P) == (rest, secs)


def test_video_length():
    assert wake.after_phrase("BuggyBot, video 30! It flickers", P) == ("It flickers", 30)
    assert wake.after_phrase("BuggyBot, clip mode! 30 bugs", P)[1] is None


def test_text_before_a_second_trigger_is_kept():
    text, _ = wake.after_phrase("Hey BuggyBot, the dialog is broken. BuggyBot, screenshot! See?", P)
    assert text.startswith("the dialog is broken")


def test_text_without_trigger_is_kept_whole():
    assert wake.after_phrase(" The menu is gone. ", P) == ("The menu is gone.", None)


def test_phrase_problem():
    assert wake.phrase_problem(P) is None
    assert "too short" in wake.phrase_problem({**P, "record": "Hey"})
    assert "similar" in wake.phrase_problem({**P, "record": "Buggy Bot Klip"})
