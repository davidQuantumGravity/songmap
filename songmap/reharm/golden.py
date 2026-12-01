"""Where golden chords can go under a melody, and which to use (docs/REHARM.md).

At every chord change X -> Y the passing engine (theory/passing.py) offers golden chords between X and Y, and X itself
can bend into its golden projection. A golden chord is only proposed on beats where the melody allows it:

    rub      a melody note one or two sixth-steps from a chord tone (33 or 67 cents): never
    clash    a semitone from a chord tone: allowed briefly, at a cost
    tone     the melody note is in the golden chord: the best case, the melody carries the change

`touched` keeps the best moment or two of each phrase and never alters the melody. `steeped` uses every good moment,
and may bend a short melody note by a sixth-step or two onto a golden chord tone.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import lru_cache

from ..theory import passing as P
from ..theory.harmony import Chord
from .leadsheet import LeadSheet, Tone

LEVELS = ("plain", "touched", "steeped")
TRIAD = {"7": "", "9": "", "maj7": "", "maj9": "", "6": "", "add9": "", "m7": "m", "m9": "m", "m6": "m", "madd9": "m",
         "mmaj7": "m", "m7b5": "dim", "dim7": "dim", "aug": "aug", "sus4": "sus4", "sus2": "sus2"}
MIN_SECONDS = 0.38                    # the shortest golden chord worth hearing
GRAZE = 0.13                          # beats: a shorter overlap than this is not heard as a rub


@dataclass(frozen=True)
class Move:
    """Golden chords taking the end of one chord's time: `chords` (symbols), each `each` beats, ending at `end`."""
    kind: str                         # strict | pair | cadence | colour | neighbour
    chords: tuple[str, ...]
    each: float
    end: float
    score: float
    bends: tuple[tuple[int, float], ...] = ()       # (melody index, new pitch)
    why: str = ""

    @property
    def start(self) -> float:
        return self.end - self.each * len(self.chords)


@dataclass
class Plan:
    sheet: LeadSheet
    level: str
    moves: list[Move] = field(default_factory=list)
    progression: list[tuple[str, float]] = field(default_factory=list)      # (symbol, beats)
    melody: list[Tone] = field(default_factory=list)

    @property
    def golden_share(self) -> float:
        """The part of the tune's time that golden chords sound."""
        return sum(m.each * len(m.chords) for m in self.moves) / max(self.sheet.beats, 1e-9)


# ------------------------------------------------------------------------------------------------- chords
def steps_of(sym: str) -> frozenset[int]:
    """A chord symbol's pitch classes, bass included, in sixth-steps."""
    c = Chord.parse(sym)
    return frozenset(round((c.root + i) * 3) % 36 for i in c.intervals) | {round(c.bass * 3) % 36}


def apart(a: int, b: int) -> int:
    return abs((a - b + 18) % 36 - 18)


def pc(pitch: float) -> int:
    return round(pitch * 3) % 36


def quality(sym: str) -> tuple[str, str, str]:
    """('Bb', 'm7', 'F') of 'Bbm7/F'."""
    head, _, bass = sym.partition("/")
    n = 2 if len(head) > 1 and head[1] in "#b" else 1
    return head[:n], head[n:], bass


@lru_cache(maxsize=4096)
def _path(x: str, y: str, natural: bool):
    a, b = Chord.parse(x), Chord.parse(y)
    ivs = lambda c: tuple(round(i * 3) for i in c.intervals)
    return P._cached(round(a.root * 3), ivs(a), round(b.root * 3), ivs(b), natural, "g" if natural else "")


def simple(sym: str) -> str:
    """The chord's triad, without its bass: what the passing lines move between."""
    root, q, _ = quality(sym)
    return root + TRIAD.get(q, q)


def projection(sym: str) -> str | None:
    """The golden chord nearest to a major or minor chord: one note stays, two bend by a sixth-step."""
    root, q, _ = quality(sym)
    if q in ("maj7", "maj9"):
        return root + "g7"                          # the golden seventh is exactly a major seventh
    t = TRIAD.get(q, q)
    return {"": root + "g", "m": "v" + root + "g"}.get(t)


# ------------------------------------------------------------------------------------------------- melody
def judge(sheet: LeadSheet, sym: str, t0: float, t1: float, bend: bool) -> tuple[float, dict[int, float], str] | None:
    """(score, bends, why) for a golden chord sounding from t0 to t1 under the melody; None if a note rubs."""
    chord = steps_of(sym)
    score, bends, notes = 0.0, {}, []
    heard = 0.0
    for i, t in enumerate(sheet.melody):
        ov = min(t.end, t1) - max(t.beat, t0)
        if ov <= 1e-6:
            continue
        near = min(apart(pc(t.pitch), c) for c in chord)
        heard += ov
        if near == 0:
            score += .6 * ov
            notes.append("tone")
            if t.beat < t0 - 1e-6:                      # held over from the Western chord: a common tone
                score += .35
        elif near <= 2 and ov > GRAZE:
            inside = t.beat >= t0 - 1e-6 and t.end <= t1 + 1e-6
            if not (bend and inside):
                return None
            target = min(chord, key=lambda c: (apart(pc(t.pitch), c), c))
            step = (target - pc(t.pitch) + 18) % 36 - 18
            bends[i] = t.pitch + step / 3
            score += .25 * ov - .25
            notes.append("bent")
        elif near == 3:
            score -= 1.1 * ov
            notes.append("clash")
        elif near <= 5:
            score -= .15 * ov
    if heard < .25 * (t1 - t0):
        score += .25                                    # the melody leaves the chord alone
        notes.append("rest")
    return score, bends, "+".join(sorted(set(notes))) or "free"


def landing(sheet: LeadSheet, y: str, at: float) -> float:
    """A bonus when the melody note sounding as Y arrives belongs to Y."""
    for t in sheet.melody:
        if t.beat - 1e-6 <= at < t.end - 1e-6:
            return .3 if pc(t.pitch) in steps_of(y) else 0.0
    return .1


# ------------------------------------------------------------------------------------------------- proposals
def _lengths(sheet: LeadSheet, room: float, n: int, spb: float) -> list[float]:
    """Beats each of n golden chords may last in `room` beats: at most half of it, and long enough to hear."""
    beat = 1.5 if sheet.meter[1] == 8 and sheet.meter[0] % 3 == 0 else 1.0
    out = [k for k in (.5 * beat, beat, 2 * beat) if k * n <= room / 2 + 1e-6 and k * spb >= MIN_SECONDS / (1 if n == 1 else 1.25)]
    return out[:2] if n > 1 else out


def proposals(sheet: LeadSheet, spb: float, bend: bool) -> list[list[Move]]:
    """For each chord span, the golden moves that could end it (best first)."""
    spans = sheet.spans()
    out: list[list[Move]] = []
    for i, (a, b, x) in enumerate(spans):
        y = spans[i + 1][2] if i + 1 < len(spans) else None
        found: list[Move] = []
        if x != "N.C.":
            options = []                                             # (kind, symbols, base score)
            if y and y != "N.C.":
                options += _between(x, y)
            p = projection(x)
            if p and y and p != y:                                   # (the last chord stays: gold must resolve)
                options.append(("colour", (p,), 1.2))
            for kind, syms, base in options:
                for each in _lengths(sheet, b - a, len(syms), spb):
                    heard = .3 * min(1.0, (each * spb - MIN_SECONDS) / .5)       # long enough to be heard as a chord
                    m = _try(sheet, kind, syms, each, b, y, base + heard, bend)
                    if m:
                        found.append(m)
            if p and b - a >= 2 * sheet.bar_beats - 1e-6:            # a long chord: out to its golden shade and back
                found += _neighbour(sheet, p, a, b, x, bend)
        out.append(sorted(found, key=lambda m: -m.score))
    return out


def _clear_bass(lab):
    """A golden chord over a held bass that rubs against its own tones (vBbg/Bb) takes its root in the bass instead."""
    if lab.kind != "golden_pedal" or all(apart(lab.bass, lab.root + i) not in (1, 2) for i in lab.ivs):
        return lab
    return replace(lab, name=lab.name.partition("/")[0], bass=lab.root, kind="golden")


def _between(x: str, y: str) -> list[tuple[str, tuple[str, ...], float]]:
    out, seen = [], set()
    xs, ys = simple(x), simple(y)
    if quality(xs)[1] in ("5",) or quality(ys)[1] in ("5",) or xs == ys:
        return out
    for natural in (False, True):
        _, l1, l2 = _path(xs, ys, natural)
        l1, l2 = _clear_bass(l1), _clear_bass(l2)
        gold = ("golden", "golden_pedal")
        if l1.kind in gold and l2.kind in gold and l1.name != l2.name:
            out.append(("pair", (l1.name, l2.name), 2.1))
        elif l2.kind in gold and l1.kind == "equal_third":
            out.append(("cadence", (l1.name, l2.name), 1.9))
        for lab in (l2, l1):
            if lab.kind in gold:
                out.append(("strict", (lab.name,), 1.9 if lab.kind == "golden" else 1.6))
    return [o for o in out if not (o[1] in seen or seen.add(o[1]))]


def _try(sheet, kind, syms, each, end, y, base, bend) -> Move | None:
    start = end - each * len(syms)
    score, bends, why = base, {}, []
    for k, s in enumerate(syms):
        got = judge(sheet, s, start + k * each, start + (k + 1) * each, bend)
        if got is None:
            return None
        score += got[0]
        bends.update(got[1])
        why.append(got[2])
    if y and y != "N.C.":
        score += landing(sheet, y, end)
    score -= .12 * max(0.0, each * len(syms) - 2)                   # long golden time must earn its place
    if abs((end / sheet.bar_beats) % 1) < 1e-6:
        score += .2                                                 # it resolves on a downbeat
    return Move(kind, tuple(syms), each, end, round(score, 3), tuple(sorted(bends.items())), ", ".join(why))


def _neighbour(sheet, p, a, b, x, bend) -> list[Move]:
    out = []
    bar = sheet.bar_beats
    k = 1
    while a + (k + 1) * bar <= b + 1e-6:
        end = a + k * bar + bar                                     # the golden bar's second half, back on the next bar
        if end < b - 1e-6:
            m = _try(sheet, "neighbour", (p,), bar / 2, end, x, 1.0, bend)
            if m:
                out.append(m)
        k += 2
    return out


# ------------------------------------------------------------------------------------------------- choosing
def reharmonize(sheet: LeadSheet, level: str = "touched", *, tempo: float | None = None, phrase_bars: int = 4,
                per_phrase: int = 2,
                bend: bool | None = None) -> Plan:
    if level not in LEVELS:
        raise ValueError(f"level must be one of {', '.join(LEVELS)}")
    spb = 60 / (tempo or sheet.tempo or 100)
    chosen: list[Move] = []
    if level != "plain":
        bend = level == "steeped" if bend is None else bend        # bend=False: every good moment, the melody unaltered
        best: list[Move] = []
        last = None
        for moves in proposals(sheet, spb, bend):
            if not moves:
                continue
            # the same golden chord again and again loses its colour: prefer another if it is nearly as good
            pick = max(moves, key=lambda m: m.score - (.45 if last and m.chords == last.chords else 0)
                       - (.15 if last and m.kind == last.kind else 0) + (0 if bend else -.1 * len(m.bends)))
            if pick.score > (.9 if level == "steeped" else 1.4):
                best.append(pick)
                last = pick
        if level == "touched":
            span = phrase_bars * sheet.bar_beats
            by: dict[int, list[Move]] = {}
            for m in best:
                by.setdefault(int((m.end - 1e-6) // span), []).append(m)
            for ms in by.values():
                ms.sort(key=lambda m: -m.score)
                keep: list[Move] = []
                for m in ms:
                    if len(keep) < per_phrase and all(abs(m.end - k.end) >= sheet.bar_beats - 1e-6 for k in keep):
                        keep.append(m)
                chosen += keep
        else:
            chosen = best
        chosen.sort(key=lambda m: m.end)
    return _build(sheet, level, chosen)


def _build(sheet: LeadSheet, level: str, moves: list[Move]) -> Plan:
    prog: list[tuple[str, float]] = []
    for a, b, x in sheet.spans():
        at = a
        for m in sorted((m for m in moves if a + 1e-6 < m.end <= b + 1e-6), key=lambda m: m.end):
            if m.start > at + 1e-6:
                prog.append((x, m.start - at))
            prog += [(s, m.each) for s in m.chords]
            at = m.end
        if b > at + 1e-6:
            prog.append((x, b - at))
    melody = list(sheet.melody)
    for m in moves:
        for i, p in m.bends:
            melody[i] = replace(melody[i], pitch=p)
    return Plan(sheet, level, moves, prog, melody)
