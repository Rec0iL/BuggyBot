import pytest

from buggybot import wake

P = {"record": "Hey BuggyBot!", "screenshot": "Screenshot, BuggyBot!", "clip": "Clip, BuggyBot!", "stop": "Stop clip, BuggyBot!"}


@pytest.mark.parametrize("text,key", [
    ("Hey BuggyBot!", "record"), ("hey buggy bot the menu is gone", "record"), ("Okay so. Hey, Bugibot.", "record"),
    ("Hey Baggy Bot", "record"), ("Screen shot, buggy bot", "screenshot"), ("Screenshot BuggyBot", "screenshot"),
    ("Klipp Buggy Bot 30", "clip"), ("Clip, BuggyBot, thirty", "clip"),
    ("Stop clip, BuggyBot!", "stop"), ("stop klip buggy bot", "stop"), ("Stop the clip, BuggyBot", "stop"), ("Stopp Clip Bagibot", "stop"),
    ("Hey BuggyBot, it broke. Screenshot, BuggyBot!", "record"),
    ("the buggy was parked behind the bottle shop", None), ("BuggyBot", None), ("Okay BuggyBot is running", None),
    ("let me clip that and send it to Bob", None), ("hey buddy", None), ("", None),
])
def test_find(text, key):
    m = wake.find(text, P)
    assert (m and m.key) == key


@pytest.mark.parametrize("text,secs,rest", [
    ("Clip BuggyBot 30! The list flickers", 30, "The list flickers"),
    ("Clip, BuggyBot, thirty seconds, it flickers", 30, "it flickers"),
    ("Clip BuggyBot dreißig Sekunden", 30, ""), ("Clip BuggyBot fünfundvierzig", 45, ""),
    ("Clip BuggyBot twenty five", 25, ""), ("Clip BuggyBot for 2 minutes", 120, ""), ("Clip BuggyBot 45s", 45, ""),
    ("Clip BuggyBot 9999", wake.MAX_SECONDS, ""), ("Clip BuggyBot 0", None, "0"),
    ("Clip BuggyBot, two buttons overlap", None, "two buttons overlap"), ("Clip BuggyBot", None, ""),
])
def test_clip_length(text, secs, rest):
    assert wake.after_phrase(text, P) == (rest, secs)


def test_text_before_a_second_trigger_is_kept():
    text, _ = wake.after_phrase("Hey BuggyBot, the dialog is broken. Screenshot, BuggyBot! See?", P)
    assert text.startswith("the dialog is broken")


def test_text_without_trigger_is_kept_whole():
    assert wake.after_phrase(" The menu is gone. ", P) == ("The menu is gone.", None)


def test_phrase_problem():
    assert wake.phrase_problem(P) is None
    assert "too short" in wake.phrase_problem({**P, "record": "Hey"})
    assert "similar" in wake.phrase_problem({**P, "record": "Klip Buggy Bot"})
