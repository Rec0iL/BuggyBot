"""Draws BuggyBot (layers for the animated mascot + the app icon) and synthesises the chimes.

Run: uv run python scripts/make_assets.py
"""
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent / "buggybot"
OUT = ROOT / "assets"
BONE, INK, RED = "#f6f1e6", "#141216", "#ec2a24"

# ---- mascot, 256x256. Each layer is a full-size picture so QML can move the pieces independently. ----


def wrench(angle: int) -> str:
    """A bone that is really a double-ended spanner."""
    head = "M-10,-76 L-10,-92 A25,25 0 0 1 -15,-130 L-9,-107 L9,-107 L15,-130 A25,25 0 0 1 10,-92 L10,-76 Z"
    parts = f'<rect x="-10" y="-84" width="20" height="168"/><path d="{head}"/><path d="{head}" transform="rotate(180)"/>'
    # outline first, then the fill on top, so the joints show no seams
    return (f'<g transform="translate(128 132) rotate({angle})" stroke-linejoin="round">'
            f'<g fill="{INK}" stroke="{INK}" stroke-width="8">{parts}</g><g fill="{BONE}">{parts}</g></g>')


LAYERS = {
    "bone1": wrench(45),
    "bone2": wrench(-45),
    "antennae": f'<g fill="none" stroke="{INK}" stroke-width="12" stroke-linecap="round"><path d="M104,66 C98,46 90,36 74,32"/><path d="M152,66 C158,46 166,36 182,32"/></g>'
                f'<g fill="none" stroke="{BONE}" stroke-width="6" stroke-linecap="round"><path d="M104,66 C98,46 90,36 74,32"/><path d="M152,66 C158,46 166,36 182,32"/></g>'
                f'<g fill="{BONE}" stroke="{INK}" stroke-width="3"><circle cx="72" cy="32" r="8"/><circle cx="184" cy="32" r="8"/></g>',
    "jaw": f'<path d="M92,160 H164 L159,200 Q157,212 145,212 H111 Q99,212 97,200 Z" fill="{BONE}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
           f'<g stroke="{INK}" stroke-width="5" stroke-linecap="round"><path d="M111,181 V198"/><path d="M122.300,181 V199"/><path d="M133.700,181 V199"/><path d="M145,181 V198"/></g>',
    "head": f'<g fill="{BONE}" stroke="{INK}" stroke-width="4"><rect x="50" y="98" width="20" height="34" rx="7"/><rect x="186" y="98" width="20" height="34" rx="7"/>'
            f'<path d="M128,54 C172,54 194,78 194,114 C194,150 168,174 128,174 C88,174 62,150 62,114 C62,78 84,54 128,54 Z"/></g>'
            # clown paint: a tapered diamond through each eye
            f'<g fill="{INK}"><path d="M98,68 Q101,92 104,110 L98,158 L92,110 Q95,92 98,68 Z"/><path d="M158,68 Q155,92 152,110 L158,158 L164,110 Q161,92 158,68 Z"/></g>'
            f'<g fill="{INK}"><circle cx="128" cy="68" r="3"/><circle cx="74" cy="92" r="2.500"/><circle cx="182" cy="92" r="2.500"/></g>',
    "eyel": f'<circle cx="98" cy="112" r="20" fill="{INK}"/>',
    "eyer": f'<circle cx="158" cy="112" r="20" fill="{INK}"/>',
}


def nose(fill: str, hollow: bool = False) -> str:
    c = f'<circle cx="128" cy="139" r="22" fill="{BONE if hollow else fill}" stroke="{INK}" stroke-width="4"/>'
    if hollow:
        return c + f'<circle cx="128" cy="139" r="16" fill="none" stroke="{fill}" stroke-width="5"/>'
    return c + '<ellipse cx="121" cy="131" rx="6" ry="4.500" fill="#fff" opacity=".75" transform="rotate(-30 121 131)"/>'


GLINT = '<circle cx="104" cy="106" r="5" fill="#fff"/><circle cx="164" cy="106" r="5" fill="#fff"/>'


def svg(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">{body}</svg>'


def icon(nose_svg: str) -> str:
    tile = (f'<rect x="8" y="8" width="240" height="240" rx="54" fill="{INK}"/>'
            f'<rect x="9.500" y="9.500" width="237" height="237" rx="52.500" fill="none" stroke="#fff" stroke-opacity=".14" stroke-width="3"/>')
    bot = "".join(LAYERS.values()) + GLINT + nose_svg
    return svg(tile + f'<g transform="translate(128 130) scale(.96) translate(-128 -128)">{bot}</g>')


def tray(nose_svg: str) -> str:
    """Panel size: only the face, with a big nose."""
    big = f'<g transform="translate(128 139) scale(1.350) translate(-128 -139)">{nose_svg}</g>'
    face = LAYERS["head"] + LAYERS["eyel"] + LAYERS["eyer"] + big
    return svg(f'<g transform="translate(128 128) scale(1.560) translate(-128 -115)">{face}</g>')


def chime(name: str, notes: list[tuple[float, float, float]], length: float) -> None:
    """notes: (start s, frequency, loudness); a soft bell made of a few decaying partials."""
    sr = 48000
    t = np.arange(int(sr * length)) / sr
    y = np.zeros_like(t)
    for start, f, amp in notes:
        u = np.clip(t - start, 0, None)
        attack = np.clip(u / 0.006, 0, 1)
        for mult, a, decay in ((1, 1, 6), (2, .35, 10), (3.010, .12, 16)):
            y += amp * a * attack * np.exp(-decay * u) * np.sin(2 * math.pi * f * mult * u)
    y *= np.clip((length - t) / 0.05, 0, 1)
    y = y / np.abs(y).max() * 0.6
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((y * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, body in LAYERS.items():
        (OUT / f"{name}.svg").write_text(svg(body))
    (OUT / "buggybot.svg").write_text(icon(nose(RED)))
    (OUT / "tray-idle.svg").write_text(tray(nose(RED, hollow=True)))
    (OUT / "tray-on.svg").write_text(tray(nose(RED)))
    chime("listening", [(0, 659.300, .8), (.09, 987.800, 1)], .55)
    chime("done", [(0, 784, .8), (.09, 587.300, .7)], .5)
    chime("nothing", [(0, 392, .7)], .35)
    subprocess.run(["pyside6-qsb", "--glsl", "100 es,120,150", "--hlsl", "50", "--msl", "12",
                    "-o", ROOT / "qml/bg.frag.qsb", ROOT / "qml/bg.frag"], check=True)
