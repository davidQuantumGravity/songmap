"""A reharmonized lead sheet as an editable score: the same arrangement plain, touched and steeped, one after another.

Only the harmony differs between the versions (and, in `steeped`, a few melody notes), so what you hear change is the
gold. The bass is written out from the chords, so it always follows them; the chords are voice-led (`hold`).
"""
from __future__ import annotations

from dataclasses import dataclass

from ..parse.clip import ClipNote, write_notes
from ..theory.harmony import Chord
from .golden import LEVELS, Plan, reharmonize
from .leadsheet import LeadSheet


@dataclass(frozen=True)
class Style:
    tempo: float
    melody: str                                   # instrument when the sampled library is installed
    chords: str
    bass: str
    walk: bool = False
    drums: str = ""
    swing: float | None = None
    range: tuple[int, int] = (52, 70)             # where the chords sit
    centre: int = 72                              # where the melody's average pitch should be, within an octave


STYLES = {
    "ballad": Style(66, "sampler/cello(attack=.05, release_mul=.15)", "sampler/grand_piano(release_mul=.15)",
                    "sampler/upright_bass", centre=65),
    "song": Style(80, "sampler/flute(attack=.04, release_mul=.15)", "sampler/nylon_guitar", "sampler/upright_bass", centre=74),
    "waltz": Style(104, "sampler/violins(attack=.05, release_mul=.13)", "sampler/folk_harp(release_mul=.16)",
                   "sampler/upright_bass", centre=72),
    "chamber": Style(72, "sampler/violins(attack=.05, release_mul=.13)", "sampler/violas(attack=.06, release_mul=.12)",
                     "sampler/cello(attack=.05, release_mul=.12)", centre=74, range=(52, 72)),
    "hymn": Style(76, "sampler/horn(attack=.06, release_mul=.15)", "clean/organ(partials=7, rolloff=1.5, attack=.03)",
                  "clean/bass(partials=4, rolloff=2, attack=.03)", centre=64),
    "swing": Style(120, "sampler/clarinet", "sampler/grand_piano(release_mul=.15)", "sampler/upright_bass", walk=True,
                   drums='{ride: {steps: "x..x.xx..x.x", vel: [.42, .24, .16, .34, .24, .16]}, hat: {steps: "...x.....x..", vel: [.3]}}',
                   swing=.64, centre=69),
    "torch": Style(72, "sampler/trumpet_harmon_mute", "sampler/rhodes_vibrato", "sampler/upright_bass", centre=69),
    "pop": Style(92, "sampler/tenor_sax", "sampler/rhodes_stereo", "sampler/flatwound_bass",
                 drums='{kick: "x.....x.x.......", snare: "....x.......x...", hat: {steps: "x.x.x.x.x.x.x.x.", vel: [.4, .22]}}', centre=66),
}
PLAIN = {"melody": "clean/organ(partials=4, rolloff=2, attack=.03, release=.12)", "chords": "epiano/still", "bass": "clean/bass"}
TARGET = {"melody": -18.0, "chords": -21.5, "bass": -22.5, "drums": -29.0}


def _has(use: str) -> bool:
    if not use.startswith("sampler/"):
        return True
    from ..instruments.sampler import library
    try:
        library.find(use.partition("/")[2].partition("(")[0])
        return True
    except Exception:                                        # noqa: BLE001  (not installed)
        return False


def palette(style: Style, sampled: bool | None = None) -> dict[str, str]:
    """The instruments: the style's recorded voices where they are installed, else quiet, stable synthesizers."""
    wanted = {"melody": style.melody, "chords": style.chords, "bass": style.bass}
    return {k: (v if sampled is not False and _has(v) else PLAIN[k]) for k, v in wanted.items()}


# ---------------------------------------------------------------------------------------------------- parts
def octave(sheet: LeadSheet, centre: int) -> int:
    """Semitones (whole octaves) that bring the melody's average pitch nearest to `centre`."""
    total = sum(t.dur for t in sheet.melody)
    mean = sum(t.pitch * t.dur for t in sheet.melody) / total
    return 12 * round((centre - mean) / 12)


def melody_notes(plan: Plan, shift: int) -> list[ClipNote]:
    """The tune, with a little shape: strong beats and higher notes slightly louder."""
    bar = plan.sheet.bar_beats
    ps = [t.pitch for t in plan.melody]
    lo, hi = min(ps), max(ps)
    out = []
    for t in plan.melody:
        strong = abs(t.beat % bar) < 1e-6
        v = .56 + .10 * (t.pitch - lo) / max(hi - lo, 1) + (.05 if strong else 0)
        out.append(ClipNote(beat=t.beat, dur=t.dur, pitches=(t.pitch + shift,), vel=round(v, 3)))
    return out


def _low(pc: float, floor: float) -> float:
    return floor + (pc - floor) % 12


def bass_notes(plan: Plan, walk: bool) -> list[ClipNote]:
    """One bass note per chord, restruck every half bar of a long one; walking: quarter notes through the chord."""
    half = plan.sheet.bar_beats / 2 if plan.sheet.meter[0] % 2 == 0 else plan.sheet.bar_beats
    out, at = [], 0.0
    segs = []
    for sym, d in plan.progression:
        segs.append((at, d, None if sym == "N.C." else Chord.parse(sym)))
        at += d
    for (a, d, c), nxt in zip(segs, segs[1:] + [(0, 0, None)]):
        if c is None:
            continue
        low = _low(c.bass, 28 if walk else 31)
        if not walk:
            k = a
            while k < a + d - 1e-6:
                stop = min(a + d, (int(k / half + 1e-6) + 1) * half)
                out.append(ClipNote(beat=k, dur=stop - k, pitches=(low,), vel=.6 if k == a else .5))
                k = stop
            continue
        tones = [low] + [low + (c.root + i - c.bass) % 12 for i in c.intervals[1:3]]
        line = [tones[0], tones[1], tones[2], tones[1]]
        n = max(1, int(round(d)))
        for j in range(n):
            p = line[j % 4]
            if j == n - 1 and n >= 3 and nxt[2] is not None:              # step into the next chord's bass
                target = _low(nxt[2].bass, 28)
                p = min((t for t in tones), key=lambda t: abs(t - target) if abs(t - target) > .5 else 9)
            out.append(ClipNote(beat=a + j * d / n, dur=d / n * .95, pitches=(p,), vel=.62 if j % 2 == 0 else .54))
    return out


def _prog(plan: Plan) -> str:
    bar = plan.sheet.bar_beats
    out, at, prev = [], 0.0, 0.0
    for sym, d in plan.progression:                          # round where chords end, not their lengths: errors must not add up
        at += d
        end = round(at / bar, 8)
        out.append(f"{sym}:{end - prev:.8f}".rstrip("0").rstrip("."))
        prev = end
    return " ".join(out)


def _quote(notes: list[ClipNote], sheet: LeadSheet) -> str:
    return write_notes(notes, bars=sheet.bars, beats_per_bar=sheet.bar_beats)


# ---------------------------------------------------------------------------------------------------- the score
def write(sheet: LeadSheet, style: str = "ballad", *, tempo: float | None = None, levels=LEVELS, sampled: bool | None = None,
          seed: int = 1, source: str = "") -> tuple[str, list[Plan]]:
    """(score text, the plan of each level)."""
    st = STYLES[style]
    tempo = tempo or st.tempo
    plans = [reharmonize(sheet, lv, tempo=tempo) for lv in levels]
    use = palette(st, sampled)
    shift = octave(sheet, st.centre)
    mode = " ".join(f"{k}={v}" for k, v in use.items())
    out = [f"# {sheet.title}: golden reharmonization ({', '.join(levels)}), made with `songmap reharm` (docs/REHARM.md)."]
    if source:
        out.append(f"# {source}")
    out.append("# The same arrangement each time; only the harmony changes. `touched` never alters the melody.")
    for p in plans:
        for m in p.moves:
            out.append(f"#   {p.level:8} bar {m.start / sheet.bar_beats + 1:5.2f}  {m.kind:9} {' - '.join(m.chords)}"
                       + (f"   (melody bends: {len(m.bends)})" if m.bends else ""))
    out.append(f'song "{sheet.title.replace(chr(34), "")} (golden)" {tempo:g} {sheet.meter[0]}/{sheet.meter[1]} {sheet.key} fps=30 seed={seed} tail=4 tuning=36edo')
    out.append(f"inst {mode}")
    if st.drums:
        out.append("kit kick=kick/v0(tune=46, decay=.26, click=.2) snare=snare/v0(tone=185, noise_decay=.13, snap=.3) hat=hat/v0(decay=.035, metal=.2) "
                   "ride=hat/v0(decay=.28, hp=3500, color=6500, metal=.85, tune=.8)")
    for p in plans:
        out.append(f"{p.level}_tune = {{notes: \"{_quote(melody_notes(p, shift), sheet)}\"}}")
        out.append(f"{p.level}_bass = {{notes: \"{_quote(bass_notes(p, st.walk), sheet)}\"}}")
        out.append(f'prog {p.level}_prog "{_prog(p)}"')
    for p in plans:
        parts = [f"melody:{p.level}_tune", f"chords:hold(voices=4, range=[{st.range[0]},{st.range[1]}])", f"bass:{p.level}_bass"]
        if st.drums:
            parts.append(f"drums:{st.drums}")
        out.append(f"{p.level:8} {sheet.bars} | {' '.join(parts)} prog={p.level}_prog dyn=mp" + (f" swing={st.swing:g}" if st.swing else ""))
    out.append("mix melody 0 hall=.22 | chords 0 hall=.18 | bass 0 hall=.06" + (" | drums 0 hall=.08" if st.drums else ""))
    out.append("master standard lufs=-18 glue=none")
    return "\n".join(out) + "\n", plans


def balance(text: str, path: str = "reharm.sm", *, workers: int | str = 0, rounds: int = 2,
            target: dict | None = None) -> str:
    """Set the faders from the rendered stems, so every tune's melody sits the same way over its accompaniment."""
    from ..export.qa import lufs
    from ..gui.mixer import effective_mix, set_mix
    from ..gui.project import parse_text
    from ..render import RenderCache, render
    cache = RenderCache()
    for _ in range(rounds):
        song = parse_text(text, path)
        r = render(song, note_cache=cache, workers=workers)
        mix = effective_mix(song)
        for part, want in (target or TARGET).items():
            if part in r.stems:
                off = want - lufs(r.stems[part])
                if abs(off) > .4:
                    text = set_mix(text, part, gain_db=float(mix.get(part, {}).get("gain_db", 0)) + max(-40.0, min(40.0, off)))
    return text


def rubs(text: str, path: str = "reharm.sm", min_beats: float = .25) -> list[tuple]:
    """Notes of different parts (or chords) a sixth-step or two apart, sounding together for `min_beats` or more."""
    from ..arrange.expand import expand
    from ..gui.project import parse_text
    from ..render import held_beats
    arr = expand(parse_text(text, path))
    notes = sorted((e.beat, e.beat + held_beats(e), float(p), part) for part, evs in arr.parts.items()
                   if part not in ("drums", "fx") for e in evs for p in e.pitches)
    out = []
    for i, (s1, e1, p1, a) in enumerate(notes):
        for s2, e2, p2, b in notes[i + 1:]:
            if s2 >= e1:
                break
            d = round(abs(p1 - p2) * 3) % 36
            if min(e1, e2) - s2 >= min_beats and min(d, 36 - d) in (1, 2):
                out.append((s2, a, p1, b, p2))
    return out

