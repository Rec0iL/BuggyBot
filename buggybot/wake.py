"""Find spoken trigger phrases in (often slightly misheard) text."""
from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

from rapidfuzz import fuzz

THRESHOLD = 85  # just above "BuggyBot" on its own (82)
CONFIRM = 55    # for the second, unprompted reading, see Listener._scan
CONFIRM_EXACT = 40  # ... when the first reading was word for word
MAX_SECONDS = 600
TOO_CLOSE = 90   # phrases more alike than this cannot be told apart
TIMED = ("video", "clip")  # a length may follow
COMMANDS = ("stop_video", "clipmode", "clipmode_off")  # nothing is recorded for these
_TOKEN = re.compile(r"\d+|[^\W\d_]+")


class Match(NamedTuple):
    key: str
    start: int   # character range of the phrase in the text
    end: int
    score: float


def fold(s: str) -> str:
    """Reduce a word to roughly how it sounds: 'Buggy' and 'Bugi' become equal."""
    s = unicodedata.normalize("NFKD", s.lower().replace("ß", "ss"))
    s = "".join(c for c in s if c.isalnum())
    for a, b in (("ph", "f"), ("ck", "k"), ("c", "k"), ("q", "k"), ("z", "s"), ("y", "i")):
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)


def _folded(phrase: str) -> str:
    return "".join(fold(w) for w in _TOKEN.findall(phrase))


def find(text: str, phrases: dict[str, str], threshold: float = THRESHOLD) -> Match | None:
    """The first phrase in the text, or None. Word splits do not matter ('Buggy Bot' == 'BuggyBot')."""
    words = [(m.start(), m.end(), fold(m.group())) for m in _TOKEN.finditer(text)]
    hits: list[Match] = []
    heard: dict[Match, int] = {}
    for key, phrase in phrases.items():
        want = _folded(phrase)
        if not want:
            continue
        best: dict[int, Match] = {}  # by first word
        for i in range(len(words)):
            got = ""
            for j in range(i, min(i + 6, len(words))):
                if words[j][2].isdigit() and not any(c.isdigit() for c in want):
                    break  # the length of a clip is not part of the phrase
                got += words[j][2]
                score = fuzz.ratio(got, want)
                if score >= threshold and (i not in best or score > best[i].score):
                    best[i] = Match(key, words[i][0], words[j][1], score)
                    heard[best[i]] = len(got)
        hits += best.values()
    if not hits:
        return None
    first = min(hits, key=lambda m: m.start)
    # the one that explains most of what was said: "BuggyBot, clip mode" also contains "BuggyBot, clip",
    # and "BuggyBot, video" is almost "BuggyBot, stop video"
    return max((m for m in hits if m.start < first.end), key=lambda m: m.score * heard[m])


def unfinished(key: str, phrases: dict[str, str]) -> bool:
    """Whether this may still become a longer phrase: "BuggyBot, clip" ... "mode"."""
    folded = {k: _folded(p) for k, p in phrases.items()}
    return any(k != key and f.startswith(folded[key]) for k, f in folded.items())


def agrees(text: str, m: Match, phrases: dict[str, str]) -> bool:
    """Whether a second reading fits as well: roughly the same phrase, and no other one better."""
    words = [fold(w) for w in _TOKEN.findall(text)]
    heard = ["".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(i + 6, len(words)) + 1)]
    score = {k: max((fuzz.ratio(h, _folded(p)) for h in heard), default=0) for k, p in phrases.items()}
    return score[m.key] >= (CONFIRM_EXACT if m.score == 100 else CONFIRM) and score[m.key] >= max(score.values()) - 2


_UNITS = {w: n for n, ws in enumerate((
    "zero null", "one ein eins eine", "two zwei", "three drei", "four vier", "five fünf", "six sechs", "seven sieben",
    "eight acht", "nine neun", "ten zehn", "eleven elf", "twelve zwölf", "thirteen dreizehn", "fourteen vierzehn",
    "fifteen fünfzehn", "sixteen sechzehn", "seventeen siebzehn", "eighteen achtzehn", "nineteen neunzehn")) for w in ws.split()}
_TENS = {w: n * 10 for n, ws in enumerate((
    "twenty zwanzig", "thirty dreißig dreissig", "forty vierzig", "fifty fünfzig", "sixty sechzig", "seventy siebzig",
    "eighty achtzig", "ninety neunzig"), 2) for w in ws.split()}


def _number(words: list[str]) -> tuple[int, int] | None:
    """(value, words used) of a number at the start of `words`."""
    w = words[0]
    if w.isdigit():
        return int(w), 1
    if w in _TENS:
        if len(words) > 1 and 0 < _UNITS.get(words[1], 0) < 10:
            return _TENS[w] + _UNITS[words[1]], 2
        return _TENS[w], 1
    if w in _UNITS:
        return _UNITS[w], 1
    unit, _, ten = w.partition("und")  # fünfundvierzig
    if ten in _TENS and unit in _UNITS:
        return _TENS[ten] + _UNITS[unit], 1
    return None


def duration(text: str) -> tuple[int | None, int]:
    """Length spoken right after the phrase -> (seconds or None, characters used)."""
    toks = list(_TOKEN.finditer(text))
    words = [t.group().lower() for t in toks]
    skip = 1 if words and words[0] in ("for", "für") else 0
    num = _number(words[skip:]) if len(words) > skip else None
    if not num:
        return None, 0
    value, used = num
    used += skip
    unit = words[used] if used < len(words) else ""
    if unit.startswith("minut") or unit == "min":
        value, used = value * 60, used + 1
    elif unit.startswith(("second", "sekunde")) or unit in ("s", "sec", "sek"):
        used += 1
    elif value < 5:
        return None, 0  # "clip, buggybot, two buttons overlap" is not a two second video
    if not value:
        return None, 0
    return min(value, MAX_SECONDS), toks[used - 1].end()


def after_phrase(text: str, phrases: dict[str, str]) -> tuple[str, int | None]:
    """Text with everything up to the first trigger removed, plus the spoken length."""
    m = find(text, phrases)
    if not m:
        return text.strip(), None
    rest, secs = text[m.end:], None
    if m.key in TIMED:
        secs, used = duration(rest)
        rest = rest[used:]
    return rest.lstrip(" ,.!?;:-–…").strip(), secs


def phrase_problem(phrases: dict[str, str]) -> str | None:
    """Why this set of phrases would not work well, for the settings page."""
    names = {"record": "first", "screenshot": "screenshot", "video": "video", "stop_video": "stop video", "clip": "clip",
             "clipmode": "clip mode", "clipmode_off": "clip mode off"}
    folded = {k: _folded(p) for k, p in phrases.items()}
    for k, f in folded.items():
        if len(f) < 6:
            return f"The {names[k]} phrase is too short and would trigger by accident. Use at least two words."
    keys = list(folded)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if fuzz.ratio(folded[a], folded[b]) >= TOO_CLOSE:
                return f"The {names[a]} and {names[b]} phrases sound too similar to tell apart."
    return None
