"""The MCP server through a real client connection, on a made-up report. The test video gets brighter with time, so every frame proves its moment."""
import asyncio
import base64
import json
import subprocess
import threading
import wave

import pytest
from mcp import Client
from PySide6.QtGui import QImage

from buggybot import media, report, store
from buggybot.mcp_server import mcp


def bug(title, recordings, **kw):
    return {"title": title, "severity": "high", "where": "Editor", "steps": ["Click it"], "actual": "nothing", "expected": "it works",
            "notes": "", "recordings": recordings, "corrections": [{"heard": "safe", "understood": "save"}], **kw}


@pytest.fixture(scope="session")
def video(tmp_path_factory):
    p = tmp_path_factory.mktemp("v") / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "nullsrc=s=640x360:r=30:d=5,geq=lum='16+T*40':cb=128:cr=128",
                    "-pix_fmt", "yuv420p", p], check=True)
    return p


@pytest.fixture
def s(tmp_path, monkeypatch, video):
    monkeypatch.setattr(store, "DATA", tmp_path / "sessions")
    monkeypatch.setattr(store, "CONFIG", tmp_path / "settings.json")
    s = store.Session.create()
    for n in (1, 2, 3):
        with wave.open(str(s.path / f"bug-0{n}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(bytes(64000))
        s.items.append({"audio": f"bug-0{n}.wav", "at": "10:00", "key": "record", "window": {"title": "Main", "app": "myapp"}, "shots": [],
                        "videos": [], "notes": [], "seconds": 2.0})
    s.items[0]["videos"], s.items[0]["starts"] = ["clip-01.mp4"], {"clip-01.mp4": 1.5}
    s.items[1]["shots"] = ["screenshot-01.png"]
    (s.path / "clip-01.mp4").write_bytes(video.read_bytes())
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=2400x1200:d=1:r=1", "-frames:v", "1", s.path / "screenshot-01.png"], check=True)
    s.save()
    s.save_texts({f"bug-0{n}.wav": {"text": t, "marked": t + "[?]", "language": "en", "words": [(2.0, "flicker", 0.9)]}
                  for n, t in ((1, "it flickers"), (2, "the safe button"), (3, "chatter"))})
    # as older versions wrote it: no id, status or log
    store.write_json(s.path / "report.json", {"title": "T", "summary": "S", "unused": [3], "agent": "x",
                                              "bugs": [bug("Flicker", [1]), bug("Save fails", [2], severity="low")]})
    return s


def call(name, **args):
    async def go():
        async with Client(mcp) as c:
            return await c.call_tool(name, args)
    r = asyncio.run(go())
    return r


def ok(name, **args):
    r = call(name, **args)
    assert not r.is_error, r.content
    return json.loads(r.content[0].text)


def pics(r):
    assert not r.is_error, r.content
    assert sum(len(c.data) for c in r.content if c.type == "image") < 750_000
    return [base64.b64decode(c.data) for c in r.content if c.type == "image"]


def second(jpeg):
    """The moment a frame of the test video was taken at."""
    return QImage.fromData(jpeg).pixelColor(300, 100).green() / 255 * 219 / 40


def test_find_and_read(s):
    (r,) = ok("list_reports")
    assert r["bugs"] == {"open": 2}
    ids = [b["id"] for b in ok("get_report", report_id=r["report"])["bugs"]]
    assert len(set(ids)) == 2
    b = ok("get_bug", bug_id=ids[0])
    assert b["recordings"][0]["transcript"] == "it flickers[?]" and b["recordings"][0]["videos"][0]["seconds"] == 5
    find = lambda **kw: [b["title"] for b in ok("search_bugs", **kw)["bugs"]]  # noqa: E731
    assert find() == ["Flicker", "Save fails"] and find(words="SAFE button") == ["Save fails"] and find(severity="low") == ["Save fails"]
    assert find(app="mya", status="open") == ["Flicker", "Save fails"] and find(since="2999-01-01") == [] == find(status="fixed")


def test_frames_are_from_the_asked_moment(s):
    f = f"{s.path.name}/clip-01.mp4"
    assert [second(p) for p in pics(call("video_frames", file=f, times=[0.5, 2, 4.5]))] == pytest.approx([0.5, 2, 4.5], abs=0.08)
    assert [second(p) for p in pics(call("video_frames", file=f, start=1, end=5, count=3))] == pytest.approx([1, 3, 4.95], abs=0.08)
    r = call("video_overview", file=f, pictures=4)
    assert len(pics(r)) == 1 and json.loads(r.content[0].text)["said_at_video_second"] == ["0.5 flicker"]
    for bad in ({}, {"times": [9]}, {"times": []}, {"times": [1] * 9}, {"start": 3, "end": 2}, {"times": [1], "crop": [0.9, 0, 0.5, 1]}):
        assert call("video_frames", file=f, **bad).is_error


def test_changes_finds_the_jump(tmp_path):
    p = tmp_path / "j.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=white:s=320x180:r=30:d=6,drawbox=c=red:t=fill:w=60:h=40:enable='gte(t,3.5)'",
                    "-pix_fmt", "yuv420p", p], check=True)
    assert media.changes(p) == [pytest.approx(3.5, abs=0.11)]
    assert media.changes(p, start=2) == [pytest.approx(3.5, abs=0.11)] and media.changes(p, start=4) == []


def test_overview_shows_what_was_there_for_a_blink(s):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=640x360:r=30:d=9,drawbox=x=300:c=black:t=fill:w=40:h=20"
                    ":enable='between(t,5,5.29)',drawbox=c=red:t=fill:w=30:h=20:enable='between(t,5.3,5.45)'",
                    "-pix_fmt", "yuv420p", s.path / "clip-01.mp4"], check=True)
    for n in (1, 2, 12):
        info = ok("video_overview", file=f"{s.path.name}/clip-01.mp4", pictures=n)
        assert any(5.3 <= t <= 5.45 for t in info["pictures_at"])


def test_screenshot_and_crop(s, tmp_path):
    f = f"{s.path.name}/screenshot-01.png"
    for crop, want in ((None, (1920, 960)), ([0.5, 0, 0.25, 0.5], (600, 600))):
        (tmp_path / "x.jpg").write_bytes(pics(call("view_screenshot", file=f, crop=crop))[0])
        assert media.size(tmp_path / "x.jpg") == want


def test_only_files_of_finished_reports(s):
    n = s.path.name
    for f in ("/etc/passwd", f"{n}/../../settings.json", f"{n}/report.json", f"{n}/bug-01.wav", "x", ""):
        assert call("view_screenshot", file=f).is_error and call("video_frames", file=f, times=[1]).is_error
    (s.path / "report.json").unlink()
    (r,) = ok("list_reports")
    assert set(r) == {"started", "unfinished"}
    assert call("get_report", report_id=n).is_error and call("listen_again", file=f"{n}/bug-01.wav").is_error
    assert call("video_frames", file=f"{n}/clip-01.mp4", times=[1]).is_error and ok("search_bugs")["found"] == 0


def test_pictures_turned_off(s):
    store.write_json(store.CONFIG, {"send_images": False})
    n = s.path.name
    assert call("view_screenshot", file=f"{n}/screenshot-01.png").is_error and call("video_overview", file=f"{n}/clip-01.mp4").is_error
    b = ok("get_bug", bug_id=s.report["bugs"][0]["id"])
    assert "clip-01" not in json.dumps(b) and "turned off" in b["recordings"][0]["pictures"]


def test_status_correction_and_restore(s):
    i = s.report["bugs"][1]["id"]
    ok("update_bug", bug_id=i, status="fixed", note="Changed save()")
    ok("correct_bug", bug_id=i, reason="says save", title="Saving fails", steps=["Open", "Save"])
    ok("correct_bug", bug_id=i, reason="better", title="Saving does nothing")
    b = s.report["bugs"][1]
    assert (b["id"], b["status"], b["title"], b["steps"]) == (i, "fixed", "Saving does nothing", ["Open", "Save"])
    assert b["original"] == {"title": "Save fails", "steps": ["Click it"]} and b["log"][0]["by"] and s.report["bugs"][0]["log"] == []
    md = (s.path / "report.md").read_text()
    assert "**Status:** Fixed" in md and "Changed save()" in md and "Corrected title" in md
    b = report.edit_bug(s, i, "You", restore=True)
    assert (b["title"], b["steps"], b["original"], b["status"]) == ("Save fails", ["Click it"], {}, "fixed")
    for bad in ({"bug_id": i}, {"bug_id": "nope", "status": "fixed"}, {"bug_id": i, "status": "done"}):
        assert call("update_bug", **bad).is_error
    assert call("correct_bug", bug_id=i, reason="why", title="  ").is_error and call("correct_bug", bug_id=i, reason="why").is_error


def test_written_again_keeps_the_old_report_and_retires_ids(s, monkeypatch):
    i = s.report["bugs"][0]["id"]
    ok("update_bug", bug_id=i, status="fixed")
    monkeypatch.setattr(report.acp, "complete", lambda *a: json.dumps({"title": "N", "summary": "", "bugs": [bug("Other", [1])]}))
    report.write_report(s, [{"marked": "x"}] * 3, store.load_settings())
    assert store.read_json(s.path / "report-old.json")["bugs"][0]["status"] == "fixed"
    assert call("update_bug", bug_id=i, status="open").is_error and s.report["bugs"][0]["status"] == "open"


def test_simultaneous_changes_all_arrive(s):
    ids = [b["id"] for b in s.report["bugs"]]
    ts = [threading.Thread(target=report.edit_bug, args=(s, ids[n % 2], f"a{n}"), kwargs={"note": str(n)}) for n in range(40)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(int(e["note"]) for b in s.report["bugs"] for e in b["log"]) == list(range(40))


def test_what_gemini_heard_reaches_agents(s, monkeypatch):
    asked = []
    monkeypatch.setattr(report.acp, "models", lambda a: [{"id": "claude-x"}, {"id": "gemini-x"}])
    monkeypatch.setattr(report.acp, "complete", lambda agent, model, system, parts, timeout: asked.append((agent, model, parts, parts[-1].read_bytes()))
                        or "Said: the save button")
    report.hear(s, "bug-02.wav", {**store.DEFAULTS, "model_agy": "claude-x"})
    agent, model, parts, sound = asked[0]
    assert (agent, model) == ("agy", "gemini-x") and len(sound) > 1000
    assert "Save fails" in str(parts) and "Flicker" not in str(parts)
    bugs = {b["title"]: b["id"] for b in s.report["bugs"]}
    assert ok("get_bug", bug_id=bugs["Save fails"])["recordings"][0]["heard"]["text"] == "Said: the save button"
    assert "heard" not in ok("get_bug", bug_id=bugs["Flicker"])["recordings"][0]
    parts = report.build_parts(s, [s.texts[i["audio"]] for i in s.items], {**store.DEFAULTS, "send_images": False}, s.path)
    assert "Gemini listened" in parts[3] and "the save button" in parts[3]


@pytest.mark.parametrize("answer", ["", "NO SOUND"])
def test_nothing_heard_is_not_saved(s, monkeypatch, answer):
    monkeypatch.setattr(report.acp, "complete", lambda *a: answer)
    with pytest.raises(report.acp.LLMError):
        report.hear(s, "bug-02.wav", {**store.DEFAULTS, "model_agy": "gemini-x"})
    assert "heard" not in s.texts["bug-02.wav"]


def test_report_deleted_while_gemini_listens(s, monkeypatch):
    monkeypatch.setattr(report.acp, "complete", lambda *a: s.delete() or "Said: hello")
    with pytest.raises(report.acp.LLMError):
        report.hear(s, "bug-02.wav", {**store.DEFAULTS, "model_agy": "gemini-x"})
    assert not s.path.exists()
