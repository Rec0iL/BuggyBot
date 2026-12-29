import asyncio
import json
import subprocess
from types import SimpleNamespace

import pytest

from buggybot import acp, report, store


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path / "sessions")
    s = store.Session.create()
    s.meta["items"] = [{"audio": "bug-01.wav", "window": {"title": "Editor", "app": "ed"}, "shots": ["screenshot-01.png"], "videos": []},
                       {"audio": "bug-02.wav", "shots": [], "videos": ["clip-01.mp4"]}]
    s.save()
    return s


GOOD = {"title": "T", "summary": "S", "bugs": [{"title": "Save fails", "severity": "High", "where": "", "steps": ["Click save", 3],
        "actual": "nothing", "expected": None, "recordings": [1, 9, "2"], "corrections": [{"heard": "safe", "understood": "save"}, "x"]}]}


def test_parse_tolerates_sloppy_answers():
    r = report.parse("Sure!\n```json\n" + json.dumps(GOOD) + "\n```", 2)
    b = r["bugs"][0]
    assert (b["severity"], b["steps"], b["expected"], b["recordings"]) == ("high", ["Click save"], "", [1])
    assert b["corrections"] == [{"heard": "safe", "understood": "save"}]
    assert r["unused"] == [2]  # nothing gets lost silently


@pytest.mark.parametrize("bad", ["", "I cannot do that", "{}", "{broken", '{"title": "x"}'])
def test_parse_rejects_unusable(bad):
    with pytest.raises(ValueError):
        report.parse(bad, 1)


def test_retry_then_files(session, monkeypatch):
    answers = iter(["nope", json.dumps(GOOD)])
    seen = []
    monkeypatch.setattr(report.acp, "complete", lambda a, m, s, parts: seen.append(list(parts)) or next(answers))
    tr = [{"marked": "Hey BuggyBot, the safe[?] button"}, {"marked": "BuggyBot, clip 30"}]
    report.write_report(session, tr, {**store.DEFAULTS, "send_images": False})
    assert any("Recording 1" in p and "the safe[?] button" in p and "BuggyBot," not in p for p in seen[0])
    assert any("nothing was said" in p for p in seen[0])
    assert "could not be used" in seen[1][-1]
    md = (session.path / "report.md").read_text()
    assert "![Screenshot](screenshot-01.png)" in md and "“safe” → “save”" in md and "recording 2" in md


def test_file_names_never_collide(session):
    assert session.file("bug", ".wav").name == "bug-01.wav"
    (session.path / "bug-07.wav").touch()
    assert session.file("bug", ".wav").name == "bug-08.wav"


def test_settings_survive_garbage(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "CONFIG", tmp_path / "s.json")
    (tmp_path / "s.json").write_text('{"silence": "soon", "notes": "Foo", "old": 1}')
    s = store.load_settings()
    assert s["silence"] == 2.0 and s["notes"] == "Foo" and "old" not in s


def test_big_screenshots_are_shrunk(tmp_path):
    """Seven full-size screenshots once broke the connection to Claude."""
    session = SimpleNamespace(path=tmp_path, items=[{"audio": "a.wav", "shots": ["big.png", "broken.png"], "videos": []}])
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "nullsrc=s=3440x1440,geq=random(1)*255:128:128",
                    "-frames:v", "1", tmp_path / "big.png"], check=True, stdin=subprocess.DEVNULL)
    (tmp_path / "broken.png").write_bytes(b"no picture")
    (tmp_path / "tmp").mkdir()
    parts = report.build_parts(session, [{"marked": "Hello"}], store.DEFAULTS, tmp_path / "tmp")
    pics = [p for p in parts if not isinstance(p, str)]
    assert [p.name for p in pics] == ["big-small.jpg"]
    assert pics[0].stat().st_size <= report.IMAGE_BYTES < (tmp_path / "big.png").stat().st_size


def test_broken_connection_is_explained(monkeypatch):
    """The agent's start-up log must not hide the reason."""
    monkeypatch.setitem(acp.AGENTS, "x", dict(name="X", cmd=["sh", "-c", "echo '[session/create] noise' >&2; exit 1"], cli="x", session_kw={}))
    with pytest.raises(acp.LLMError) as e:
        acp.complete("x", "", "s", ["hi"], 20)
    assert str(e.value).startswith("X failed: ") and len(str(e.value)) > len("X failed: ") and "[session/" not in str(e.value)


@pytest.mark.parametrize("agent, count", [("claude", 25), ("agy", report.MAX_IMAGES)])
def test_only_an_ai_that_opens_pictures_itself_is_offered_all(tmp_path, monkeypatch, agent, count):
    monkeypatch.setattr(report, "picture", lambda *a, **k: b"jpg")
    shots = [f"s{i}.png" for i in range(25)]
    for s in shots:
        (tmp_path / s).touch()
    (tmp_path / "tmp").mkdir()
    session = SimpleNamespace(path=tmp_path, items=[{"audio": "a.wav", "shots": shots, "videos": []}])
    parts = report.build_parts(session, [{"marked": "Hello"}], {**store.DEFAULTS, "agent": agent}, tmp_path / "tmp")
    assert len({p.name for p in parts if not isinstance(p, str)}) == count


def test_text_before_looking_at_a_picture_is_not_the_answer():
    client = acp._Client()
    say = lambda t: SimpleNamespace(session_update="agent_message_chunk", content=SimpleNamespace(type="text", text=t))
    for u in (say("Let me look {"), SimpleNamespace(session_update="tool_call"), say("{}")):
        asyncio.run(client.session_update("s", u))
    assert client.text == ["{}"]
