"""Lead sheets: a melody and its chord symbols, read from MusicXML (.mxl, .musicxml, .xml).

Every bar is laid out at its meter's full length, so a short pickup bar starts with rests and a bar that is written
too long or too short can't shift the rest of the tune. Repeats are not unfolded: pick the bars you want with `clip`.
"""
from __future__ import annotations

import io
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field, replace

from ..parse.errors import SongError

STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAX_BYTES = 16 << 20
# MusicXML chord kinds -> the engine's chord qualities; extensions the engine has no symbol for lose their top notes
KINDS = {"major": "", "minor": "m", "augmented": "aug", "diminished": "dim", "dominant": "7", "major-seventh": "maj7",
         "minor-seventh": "m7", "diminished-seventh": "dim7", "augmented-seventh": "7", "half-diminished": "m7b5",
         "major-minor": "mmaj7", "major-sixth": "6", "minor-sixth": "m6", "dominant-ninth": "9", "major-ninth": "maj9",
         "minor-ninth": "m9", "dominant-11th": "9", "major-11th": "maj9", "minor-11th": "m9", "dominant-13th": "9",
         "major-13th": "maj9", "minor-13th": "m9", "suspended-second": "sus2", "suspended-fourth": "sus4", "power": "5",
         "min": "m", "maj": "", "min7": "m7", "maj7": "maj7", "7": "7", "dim": "dim", "aug": "aug", "m7b5": "m7b5",
         "dim7": "dim7", "6": "6", "min6": "m6", "9": "9", "min9": "m9", "maj9": "maj9", "maj69": "6", "sus47": "sus4",
         "minMaj7": "mmaj7", "": "", "other": ""}
SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
MAJOR = {f: FLATS[f * 7 % 12] if f <= 0 else SHARPS[f * 7 % 12] for f in range(-6, 7)}
MINOR = {f: SHARPS[(f * 7 + 9) % 12] if f >= 0 else FLATS[(f * 7 + 9) % 12] for f in range(-6, 7)}


@dataclass(frozen=True)
class Tone:
    """One melody note: beats (quarter notes) from the start, and a MIDI pitch (fractional in 36-ET)."""
    beat: float
    dur: float
    pitch: float

    @property
    def end(self) -> float:
        return self.beat + self.dur


@dataclass
class LeadSheet:
    title: str
    meter: tuple[int, int]
    key: str                                                    # the engine's key name: "Eb", "Am"
    bars: int
    melody: list[Tone]
    chords: list[tuple[float, str]]                             # (beat, symbol); the last one lasts to the end
    tempo: float | None = None
    pickup: float = 0.0                                         # beats of rest before the first bar's music
    credits: dict = field(default_factory=dict)

    @property
    def bar_beats(self) -> float:
        return self.meter[0] * 4 / self.meter[1]

    @property
    def beats(self) -> float:
        return self.bars * self.bar_beats

    def spans(self) -> list[tuple[float, float, str]]:
        """(start, end, symbol) covering the tune; "N.C." before the first chord. Repeats of a chord are merged."""
        out: list[list] = []
        if not self.chords or self.chords[0][0] > 1e-6:
            out.append([0.0, 0.0, "N.C."])
        for b, sym in self.chords:
            if out and out[-1][2] == sym:
                continue
            if out and abs(out[-1][0] - b) < 1e-6:              # two symbols on one beat: the later one stands
                out[-1][2] = sym
                continue
            out.append([b, 0.0, sym])
        for a, nxt in zip(out, out[1:] + [[self.beats]]):
            a[1] = nxt[0]
        return [tuple(x) for x in out if x[1] - x[0] > 1e-6]

    def clip(self, first: int, last: int) -> "LeadSheet":
        """Bars first..last (counting from 1), as a lead sheet of its own."""
        if not 1 <= first <= last <= self.bars:
            raise SongError(f"bars {first}-{last}: the tune has bars 1-{self.bars}")
        a, b = (first - 1) * self.bar_beats, last * self.bar_beats
        mel = [Tone(max(t.beat, a) - a, min(t.end, b) - max(t.beat, a), t.pitch) for t in self.melody
               if t.beat < b - 1e-6 and t.end > a + 1e-6]
        before = [c for c in self.chords if c[0] <= a + 1e-6]
        ch = ([(0.0, before[-1][1])] if before else []) + [(x - a, s) for x, s in self.chords if a + 1e-6 < x < b - 1e-6]
        return replace(self, bars=last - first + 1, melody=mel, chords=ch, pickup=0.0)

    def cut(self, spec: str, end: str | None = None) -> "LeadSheet":
        """Bars by ranges played one after another: "1-30,33-34" skips a first ending, "1-32,1-16" goes back.
        `end` replaces the last bar's chords with one (a turnaround with the tune's own last chord)."""
        out = None
        for r in spec.split(","):
            m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", r)
            if not m:
                raise SongError(f"bars must look like 1-16 or 1-30,33-34, not {spec}")
            c = self.clip(int(m[1]), int(m[2]))
            if out is None:
                out = c
                continue
            at = out.beats
            out = replace(out, bars=out.bars + c.bars, melody=out.melody + [replace(t, beat=t.beat + at) for t in c.melody],
                          chords=out.chords + [(b + at, s) for b, s in c.chords])
        if end:
            at = out.beats - out.bar_beats
            out = replace(out, chords=[x for x in out.chords if x[0] < at - 1e-6] + [(at, end)])
        return out

    def transpose(self, semitones: int) -> "LeadSheet":
        if not semitones:
            return self
        major = (_root(self.key)[0] + semitones + (3 if self.key.endswith("m") else 0)) % 12
        names = list(FLATS)
        if major in (2, 4, 7, 9, 11):                           # a sharp key: its own notes as sharps, borrowed ones as usual
            names = [SHARPS[p] if (p - major) % 12 in (0, 2, 4, 5, 7, 9, 11) or p in (1, 6) else FLATS[p] for p in range(12)]
        key = names[(_root(self.key)[0] + semitones) % 12] + ("m" if self.key.endswith("m") else "")
        return replace(self, key=key, melody=[replace(t, pitch=t.pitch + semitones) for t in self.melody],
                       chords=[(b, _move(s, semitones, names)) for b, s in self.chords])


def _root(sym: str) -> tuple[int, str]:
    m = re.match(r"([A-G])([#b]?)(.*)", sym)
    if not m:
        raise SongError(f"chord '{sym}' has no root")
    return (STEP[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]) % 12, m[3]


def _move(sym: str, n: int, names: list[str]) -> str:
    if sym == "N.C.":
        return sym
    head, _, bass = sym.partition("/")
    r, rest = _root(head)
    return names[(r + n) % 12] + rest + ("/" + names[(_root(bass)[0] + n) % 12] if bass else "")


# --------------------------------------------------------------------------------------------------- MusicXML
def load(path: str, title: str | None = None) -> LeadSheet:
    with open(path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    return loads(data, title or os.path.splitext(os.path.basename(path))[0].replace("_", " "))


def loads(data: bytes, title: str = "untitled") -> LeadSheet:
    if len(data) > MAX_BYTES:
        raise SongError("this file is too large to be a lead sheet")
    if data[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise SongError("this .mxl file is damaged") from None
        names = [n for n in z.namelist() if n.lower().endswith((".xml", ".musicxml")) and not n.startswith("META-INF")]
        if not names:
            raise SongError("no score inside this .mxl file")
        if z.getinfo(names[0]).file_size > MAX_BYTES:
            raise SongError("the score inside this .mxl file is too large")
        data = z.read(names[0])
    if b"<!ENTITY" in data:                                      # an external file can't make the parser expand entities
        raise SongError("this MusicXML file declares entities; that isn't supported")
    try:
        root = ET.fromstring(re.sub(rb"<!DOCTYPE[^>]*>", b"", data))
    except ET.ParseError as e:
        raise SongError(f"not a MusicXML score: {e}") from None
    part = root.find(".//part")
    if root.tag != "score-partwise" or part is None:
        raise SongError("not a partwise MusicXML score")
    title = (root.findtext("work/work-title") or root.findtext("movement-title") or "").strip() or title
    return _read(part, title)


def _num(x) -> int:
    return int(float(x or 0))


def _symbol(h) -> str | None:
    r = h.find("root")
    if r is None:
        return "N.C." if h.findtext("kind") == "none" else None
    kind = (h.findtext("kind") or "").strip()
    if kind == "none":
        return "N.C."
    q = KINDS.get(kind, "m" if kind.startswith("min") else "7" if kind.startswith("dom") else "")
    for d in h.findall("degree"):
        v, alter, typ = _num(d.findtext("degree-value")), _num(d.findtext("degree-alter")), d.findtext("degree-type")
        if typ == "alter" and v == 5 and alter == -1:
            q = {"m7": "m7b5", "m": "dim"}.get(q, q)
        elif typ == "add" and v == 7 and q in ("", "m") and alter == -1:
            q += "7"
    acc = {1: "#", -1: "b", 0: ""}
    name = lambda e, k: e.findtext(f"{k}-step").strip() + acc.get(_num(e.findtext(f"{k}-alter")), "")
    b = h.find("bass")
    root, bass = _plain(name(r, "root")), _plain(name(b, "bass")) if b is not None else None
    return root + q + (f"/{bass}" if bass and bass != root else "")


def _plain(n: str) -> str:
    return {"E#": "F", "B#": "C", "Cb": "B", "Fb": "E"}.get(n, n)


def _read(part, title: str) -> LeadSheet:
    div, meter, fifths, mode, tempo = 1, (4, 4), 0, None, None
    melody: list[Tone] = []
    chords: list[tuple[float, str]] = []
    start, bars, pickup, seen_meter = 0.0, 0, 0.0, False
    for m in part.findall("measure"):
        pos, notes, syms, longest = 0.0, [], [], 0.0
        for e in m:
            if e.tag == "attributes":
                div = _num(e.findtext("divisions")) or div
                t = e.find("time/beats")
                if t is not None and not seen_meter and t.text.isdigit():
                    meter, seen_meter = (int(t.text), _num(e.findtext("time/beat-type"))), True
                k = e.find("key/fifths")
                if k is not None and not melody:
                    fifths, mode = _num(k.text), e.findtext("key/mode")
            elif e.tag == "harmony":
                s = _symbol(e)
                if s:
                    syms.append((pos + float(e.findtext("offset") or 0) / div, s))
            elif e.tag == "note" and e.find("grace") is None and e.find("chord") is None:
                dur = float(e.findtext("duration") or 0) / div
                p = e.find("pitch")
                if p is not None and (e.findtext("voice") or "1") == "1":
                    midi = 12 * (_num(p.findtext("octave")) + 1) + STEP[p.findtext("step")] + _num(p.findtext("alter"))
                    notes.append((pos, dur, midi, {t.get("type") for t in e.findall("tie")}))
                pos += dur
            elif e.tag == "backup":
                pos -= float(e.findtext("duration") or 0) / div
            elif e.tag == "forward":
                pos += float(e.findtext("duration") or 0) / div
            s = e if e.tag == "sound" else e.find("sound")
            if s is not None and s.get("tempo") and tempo is None:
                tempo = float(s.get("tempo"))
            longest = max(longest, pos)
        full = meter[0] * 4 / meter[1]
        shift = full - longest if not bars and 0 < longest < full - 1e-6 else 0.0    # a pickup sits at its bar's end
        pickup = shift or pickup
        for b, d, p, tie in notes:
            b, d = b + shift, min(d, full - b - shift)
            if d <= 1e-6:
                continue
            prev = melody[-1] if melody else None
            if "stop" in tie and prev and prev.pitch == p and abs(prev.end - (start + b)) < 1e-6:
                melody[-1] = replace(prev, dur=prev.dur + d)
            else:
                melody.append(Tone(start + b, d, float(p)))
        chords += [(start + min(b + shift, full - .25), s) for b, s in syms]
        start += full
        bars += 1
    if not melody or not chords:
        raise SongError("a lead sheet needs a melody and chord symbols")
    chords.sort(key=lambda c: c[0])
    last = next(s for _, s in reversed(chords) if s != "N.C.")
    r, rest = _root(last)
    minor = mode == "minor" or (mode is None and bool(re.match(r"m(?!aj)", rest)) and MINOR.get(fifths, "?")[:1] == last[:1])
    key = MINOR.get(fifths, "A") + "m" if minor else MAJOR.get(fifths, "C")
    return LeadSheet(title, meter, key, bars, melody, chords, tempo, pickup)
