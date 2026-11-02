"""Templates for new songs (docs/GUI.md §5): the files in `templates/`, and the header rewrite that gives a copy
its own title, tempo, meter and key (moving its chords into the new key).

A template is a valid song whose first lines are `# template: <title>` and `# about: <one paragraph>`.
"""
from __future__ import annotations

import os
import re

from ..parse.errors import NotationError
from ..theory.harmony import NO_CHORD, Chord
from ..theory.keys import parse_key
from ..theory.tuning import pc_semitones
from .harmony_library import pitch_name

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
_META = re.compile(r"^#\s*(template|about):\s*(.*)$")
# song "Title" tempo meter key ...  (the key may be quoted: "D dorian")
SONG_LINE = re.compile(r'^(?P<lead>\s*song\s+)"(?P<title>[^"]*)"\s+(?P<tempo>\S+)\s+(?P<meter>\S+)\s+'
                       r'(?P<key>"[^"]*"|\S+)(?P<rest>.*)$', re.M)


def _parse(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    meta, body = {}, []
    for line in text.splitlines():
        m = _META.match(line)
        if m and not body:
            meta[m.group(1)] = m.group(2).strip()
        else:
            body.append(line)
    text = "\n".join(body).lstrip("\n") + "\n"
    head = SONG_LINE.search(text)
    tid = os.path.splitext(os.path.basename(path))[0]
    return {"id": tid, "title": meta.get("template", tid), "about": meta.get("about", ""),
            "tempo": head["tempo"] if head else "", "meter": head["meter"] if head else "",
            "key": head["key"].strip('"') if head else "", "text": text}


def templates() -> list[dict]:
    """Every template, in file-name order (00_blank first)."""
    return [_parse(os.path.join(DIR, n)) for n in sorted(os.listdir(DIR)) if n.endswith(".sm")]


def template(tid: str) -> dict | None:
    return next((t for t in templates() if t["id"] == tid), None)


_CHORD_TOK = re.compile(r'^(?P<sym>[\^v]*[A-G][#b]?[^:\s"]*)(?P<len>:[^\s"]*)?$')
_ROOT = re.compile(r"[\^v]*[A-G][#b]?")
_CHORDS_LINE = re.compile(r"^(?P<lead>\s*chords\s+)(?P<body>[^#\n]*)", re.M)
_PROG = re.compile(r'\bprog="(?P<body>[^"]*)"')
_KEY_SET = re.compile(r'\bkey=(?P<q>"?)(?P<tonic>[\^v]*[A-G][#b]?)')
# the diatonic chord on a degree, by its intervals above the root (QUALITY's names)
_DIATONIC = {(4, 7): "", (3, 7): "m", (3, 6): "dim", (4, 8): "aug", (4, 7, 11): "maj7", (4, 7, 10): "7",
             (3, 7, 10): "m7", (3, 6, 10): "m7b5", (3, 6, 9): "dim7", (3, 7, 11): "mmaj7"}


def _stack(scale: tuple, d: int, n: int) -> tuple:
    """Intervals of the n-note chord stacked in thirds on degree d of a 7-note scale."""
    return tuple(round(scale[(d + 2 * k) % 7] + 12 * ((d + 2 * k) // 7) - scale[d], 6) for k in range(1, n))


class _Mover:
    """Moves chords from one key to another by scale degree: a chord on degree d moves to degree d of the new
    key, and a diatonic triad or seventh takes the new scale's quality there (G D Em C in G major is
    Am Em F Dm in A minor). Melodies are scale degrees too, so they stay with their chords. Chromatic chords,
    and keys whose scales differ in size, move with the tonic and keep their quality."""

    def __init__(self, old: str, new: str):
        (self.t0, self.s0), (self.t1, self.s1) = parse_key(old), parse_key(new)
        self.by_degree = len(self.s0) == len(self.s1) == 7

    def degree(self, pc: float) -> int | None:
        rel = pc_semitones(pc - self.t0)
        return next((d for d, x in enumerate(self.s0) if abs(pc_semitones(x) - rel) < 1e-6), None) \
            if self.by_degree else None

    def pc(self, pc: float) -> float:
        d = self.degree(pc)
        return pc_semitones(self.t1 + self.s1[d] if d is not None else pc + self.t1 - self.t0)

    def chord(self, tok: str) -> str:
        m = _CHORD_TOK.match(tok)
        if not m or m["sym"] in NO_CHORD:
            return tok
        try:
            chord = Chord.parse(m["sym"])
        except (NotationError, ValueError, KeyError):
            return tok
        head, slash, _ = m["sym"].partition("/")
        suffix = head[_ROOT.match(head).end():]
        d, ivs = self.degree(chord.root), tuple(round(i, 6) for i in chord.intervals[1:])
        if d is not None and len(ivs) in (2, 3) and ivs == _stack(self.s0, d, len(ivs) + 1):
            suffix = _DIATONIC.get(_stack(self.s1, d, len(ivs) + 1), suffix)
        out = pitch_name(self.pc(chord.root)) + suffix
        if slash:
            out += "/" + pitch_name(self.pc(chord.bass))
        return out + (m["len"] or "")


def transpose(text: str, old: str, new: str) -> str:
    """Move every chord symbol (the `chords` line, prog="...") and section key (key=...) from key `old` to
    key `new` (`_Mover`). Melodies written as scale degrees follow the key on their own."""
    mv = _Mover(old, new)
    move = lambda body: re.sub(r"[^\s|]+", lambda t: mv.chord(t[0]), body)
    text = _CHORDS_LINE.sub(lambda m: m["lead"] + move(m["body"]), text)
    text = _PROG.sub(lambda m: f'prog="{move(m["body"])}"', text)
    return _KEY_SET.sub(lambda m: f'key={m["q"]}{pitch_name(mv.pc(parse_key(m["tonic"])[0]))}', text)


def retitle(text: str, title: str = "", tempo: str = "", meter: str = "", key: str = "") -> str:
    """Rewrite the `song` line's title, tempo, meter and key; empty values keep what is there. A new key moves
    the chords with it (`transpose`). Text without a `song` line (a YAML map) comes back unchanged."""
    head = SONG_LINE.search(text)
    if head and key.strip() and key.strip() != head["key"].strip('"'):
        try:
            text = transpose(text, head["key"].strip('"'), key.strip())
        except NotationError:
            pass                                         # an unreadable key: `songmap check` will say so

    def repl(m: re.Match) -> str:
        k = key.strip() or m["key"]
        if " " in k and not k.startswith('"'):
            k = f'"{k}"'
        t = (title.strip() or m["title"]).replace('"', "'")
        return f'{m["lead"]}"{t}" {tempo.strip() or m["tempo"]} {meter.strip() or m["meter"]} {k}{m["rest"]}'
    return SONG_LINE.sub(repl, text, count=1)
