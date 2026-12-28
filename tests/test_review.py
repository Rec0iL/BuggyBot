"""Editing a session before its report: text stays with its recording, only its own files go."""
import pytest

from buggybot import store


@pytest.fixture
def s(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    s = store.Session.create()
    for n in (1, 2, 3):
        (s.path / f"bug-0{n}.wav").write_bytes(b"old")
        s.items.append({"audio": f"bug-0{n}.wav", "shots": [], "videos": [], "seconds": 1})
    s.items[1].update(shots=["screenshot-01.png"], videos=["clip-01.mp4"])
    (s.path / "screenshot-01.png").touch(), (s.path / "clip-01.mp4").touch()
    s.save()
    store.write_json(s.path / "transcript.json", {"items": [{"text": t} for t in ("one", "two", "three")]})  # old format
    return s


def texts(s):
    return {a: t["text"] for a, t in store.Session(s.path).texts.items()}


def test_delete_recording_keeps_other_texts(s):
    s.remove_item("bug-02.wav")
    assert texts(s) == {"bug-01.wav": "one", "bug-03.wav": "three"}
    assert sorted(p.name for p in s.path.iterdir()) == ["bug-01.wav", "bug-03.wav", "session.json", "transcript.json"]


def test_reused_file_name_gets_no_old_text(s):
    s.remove_item("bug-03.wav")
    assert s.file("bug", ".wav").name == "bug-03.wav" and "bug-03.wav" not in texts(s)


def test_delete_only_the_video(s):
    s.remove_item("bug-02.wav", "clip-01.mp4")
    assert s.items[1]["videos"] == [] and s.items[1]["shots"] == ["screenshot-01.png"]
    assert not (s.path / "clip-01.mp4").exists() and (s.path / "bug-02.wav").exists() and len(texts(s)) == 3


@pytest.mark.parametrize("name", ["../../x", "bug-01.wav", "session.json", "screenshot-01.png"])
def test_foreign_files_are_not_deleted(s, name):
    before = sorted(s.path.iterdir())
    s.remove_item("bug-01.wav", name)
    s.remove_item("nope.wav")
    assert sorted(s.path.iterdir()) == before


def test_replace_audio(s):
    new = s.path / "retake.wav"
    new.write_bytes(b"new")
    s.replace_audio("bug-01.wav", new, 4.24)
    assert [i["audio"] for i in store.Session(s.path).items] == ["bug-04.wav", "bug-02.wav", "bug-03.wav"]
    assert (s.path / "bug-04.wav").read_bytes() == b"new" and not (s.path / "bug-01.wav").exists() and not new.exists()
    assert texts(s) == {"bug-02.wav": "two", "bug-03.wav": "three"}
