"""Pictures out of videos and screenshots, made with ffmpeg."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path


def _run(*cmd) -> bytes:
    # stdin closed: the MCP server's own stdin carries the protocol, ffmpeg would read from it
    r = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace").strip()[-300:] or f"{cmd[0]} failed")
    return r.stdout


def duration(video: Path) -> float:
    return float(_run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video))


def size(file: Path) -> tuple[int, int]:
    w, h = _run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", file).split(b",")[:2]
    return int(w), int(h)


def stills(video: Path, out_dir: Path, count: int = 4, late: bool = False) -> list[Path]:
    """Pictures from a video, for an AI that cannot watch it: evenly spaced, or more of them near the end."""
    dur = duration(video)
    out = []
    for i in range(count):
        try:
            data = picture(video, dur * (1 - ((count - i - 0.5) / count) ** 2) if late else dur * (i + 0.5) / count)
        except RuntimeError:
            continue
        out.append(out_dir / f"{video.stem}-still{i + 1}.jpg")
        out[-1].write_bytes(data)
    return out


def picture(file: Path, at: float | None = None, crop: tuple | None = None, width: int = 1280, max_bytes: int = 0) -> bytes:
    """One JPEG: a screenshot, or the video frame at `at` seconds. `crop` is left, top, width, height as shares of the picture."""
    vf = [f"crop=iw*{crop[2]:.4f}:ih*{crop[3]:.4f}:iw*{crop[0]:.4f}:ih*{crop[1]:.4f}"] if crop else []
    seek = [] if at is None else ["-ss", f"{at:.3f}"]
    data = b""
    for w, q in ((width, 3), (width, 8), (width * 3 // 4, 9), (width // 2, 10), (width // 3, 12)):
        data = _run("ffmpeg", "-v", "error", *seek, "-i", file, "-frames:v", 1, "-vf", ",".join([*vf, f"scale='min({w},iw)':-2"]),
                    "-pix_fmt", "yuvj444p", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", q, "-")  # 444: small coloured text stays readable
        if not data:
            raise RuntimeError("no picture at that time")
        if not max_bytes or len(data) <= max_bytes:
            break
    return data


def contact_sheet(video: Path, times: list[float], columns: int, max_bytes: int) -> bytes:
    """All moments in one picture, each labelled with its time."""
    inputs, graph = [], []
    for n, t in enumerate(times):
        inputs += ["-ss", f"{t:.3f}", "-i", video]
        graph.append(f"[{n}:v]trim=end_frame=1,setpts=PTS-STARTPTS,scale={800 // columns * 2}:-2,setsar=1,pad=iw:ih+28:0:28:black,"
                     f"drawtext=text='{t:.2f}s':x=6:y=5:fontsize=20:fontcolor=white[v{n}]")
    graph.append("".join(f"[v{n}]" for n in range(len(times))) + f"concat=n={len(times)},tile={columns}x{-(-len(times) // columns)}:padding=4")
    data = b""
    for q in (4, 8, 14, 22):
        data = _run("ffmpeg", "-v", "error", *inputs, "-filter_complex", ";".join(graph), "-frames:v", 1, "-pix_fmt", "yuvj420p",
                    "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", q, "-")
        if len(data) <= max_bytes:
            break
    return data


def changes(video: Path, count: int = 12, start: float = 0, end: float | None = None) -> list[float]:
    """The moments at which the picture changes most, in order."""
    # shortcut: compares at 480 px, so a change of a few pixels can be missed; frames at exact times show it
    out = _run("ffmpeg", "-v", "error", "-ss", start, *(["-t", end - start] if end else []), "-i", video, "-an",
               "-vf", "scale=480:-2,select='gt(scene,0.0005)',metadata=print:file=-", "-f", "null", "-").decode()
    found = [(float(score), start + float(t)) for t, score in re.findall(r"pts_time:([\d.]+)\s+lavfi\.scene_score=([\d.]+)", out)]
    best: list[float] = []
    for _, t in sorted(found, reverse=True):
        if all(abs(t - b) >= 0.4 for b in best):
            best.append(t)
        if len(best) == count:
            break
    return [round(t, 2) for t in sorted(best)]


def mp3(audio: Path, start: float, end: float) -> bytes:
    return _run("ffmpeg", "-v", "error", "-ss", start, "-t", end - start, "-i", audio, "-ac", 1, "-b:a", "48k", "-f", "mp3", "-")
