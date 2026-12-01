"""Four classical piano pieces for tools/familiar.py, with their own notes and a few golden chords.

The notes were read from Mutopia Project editions (the compositions are in the public domain):
    Clair de Lune   Mutopia-2010/12/21-1778, public domain (ed. after Fromont 1905)
    Gymnopédie 1    Mutopia-2014/12/14-37, public domain (ed. after Dover)
    Für Elise       Mutopia-2015/08/18-931, public domain (ed. after Breitkopf & Härtel 1888)
    Moonlight       Mutopia-2007/02/11-276, CC BY-SA 2.5 (Stewart Holmes, after Berners 1908)

In a golden window the accompaniment notes that start there move to the nearest tone of the golden chord, and held notes that
would rub are released. Where nothing would be struck (`pulse`) the golden chord is touched softly. Themes keep their notes.
"""
from __future__ import annotations

import re
from dataclasses import replace
from fractions import Fraction

STEP = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
LETTERS = "cdefgab"
NOTE = r"([a-g])(isis|is|eses|es|ff|f|ss|s)?([',]*)"
TOKEN = re.compile(rf"\\times (\d)/(\d) \{{|\}}|<([^>]*)>(\d+\.*)?(~)?|([rsR])(\d+\.*)?(?:\*(\d+))?|{NOTE}(\d+\.*)?(\\rest)?(~)?")
ALTER = {"": 0, "is": 1, "isis": 2, "es": -1, "eses": -2, "f": -1, "ff": -2, "s": 1, "ss": 2}


def _length(text: str) -> Fraction:
    n, dots = int(text.rstrip(".")), text.count(".")
    return Fraction(4, n) * (2 - Fraction(1, 2 ** dots))


def lily(text: str, relative: int | None = None) -> list[tuple[float, float, tuple[int, ...]]]:
    """[(beat, beats, pitches)] of a plain LilyPond voice; `relative`: the MIDI number of the \\relative pitch (a C)."""
    ref = None if relative is None else (0, relative // 12)            # (letter, octave), MIDI octave
    at, dur, scale, out, tied = Fraction(0), Fraction(1), Fraction(1), [], {}

    def pitch(letter, alter, marks, ref):
        i, up = LETTERS.index(letter), marks.count("'") - marks.count(",")
        if ref is None:
            octave = 4 + up                                            # absolute: c is C3 (MIDI 48)
        else:
            octave = min((ref[1] + k for k in (-1, 0, 1)), key=lambda o: abs(7 * o + i - 7 * ref[1] - ref[0])) + up
        return 12 * octave + STEP[letter] + ALTER[alter or ""], (i, octave)

    for m in TOKEN.finditer(text.replace("~", "~ ").replace(" ~", "~").replace("|", " ")):
        if m[1]:
            scale = Fraction(int(m[1]), int(m[2]))
            continue
        if m[0] == "}":
            scale = Fraction(1)
            continue
        if m[3] is not None:                                           # a chord
            ps, r, first = [], ref, None
            for letter, alter, marks in re.findall(NOTE, m[3]):
                p, r2 = pitch(letter, alter, marks, r)
                r = r2 if ref is not None else None
                first = first or r2
                ps.append(p)
            ref = first if ref is not None else None
            dur, tie = _length(m[4]) if m[4] else dur, bool(m[5])
        elif m[6]:                                                     # a rest
            dur = _length(m[7]) if m[7] else dur
            at += dur * scale * int(m[8] or 1)
            tied = {}
            continue
        else:
            p, r2 = pitch(m[9], m[10], m[11], ref)
            ref = r2 if ref is not None else None
            dur, tie = _length(m[12]) if m[12] else dur, bool(m[14])
            if m[13]:                                                  # a rest written as a pitch
                at += dur * scale
                tied = {}
                continue
            ps = [p]
        d, new, now = dur * scale, [], {}
        for p in ps:
            if p in tied:                                              # tied over: lengthen the note it came from
                k = tied[p]
                out[k] = (out[k][0], out[k][1] + d, out[k][2])
                now[p] = k
            else:
                out.append((at, d, (p,)))
                now[p] = len(out) - 1
        tied = now if tie else {}
        at += d
    return [(float(b), float(d), ps) for b, d, ps in out]


ELISE_UP = """r4 e''16 dis'' e'' dis'' e'' b' d'' c'' a'8 r16 c' e' a' b'8 r16 e' gis' b' c''8 r16 e' e'' dis'' e'' dis'' e'' b' d'' c'' a'8 r16 c' e' a' b'8 r16 e' c'' b'
a'8 r16 b' c'' d'' e''8. g'16 f'' e'' d''8. f'16 e'' d'' c''8. e'16 d'' c'' b'8 r16 e' e'' r r e'' e''' r r dis'' e''8 r16 dis'' e'' dis'' e''16 dis'' e'' b' d'' c''
a'8 r16 c' e' a' b'8 r16 e' gis' b' c''8 r16 e' e'' dis'' e'' dis'' e'' b' d'' c'' a'8 r16 c' e' a' b'8 r16 e' c'' b' a'4 r8"""
ELISE_LOW = """r4. r4. a,16 e a r r8 e,16 e gis r r8 a,16 e a r r8 r4. a,16 e a r r8 e,16 e gis r r8 a,16 e a r r8 c16 g c' r r8 g,16 g b r r8 a,16 e a r r8 e,16 e e' r r e'
e'' r r dis'' e'' r r16 dis'' e'' r r8 r4. a,16 e a r r8 e,16 e gis r r8 a,16 e a r r8 r4. a,16 e a r r8 e,16 e gis r r8 a,16 e a r r8"""

MOON_TOP = "s1*4 s2 r4 gis'8. gis16 gis2. gis8. gis16 gis2 a2 gis2 fis4 b e,1"
MOON_MID = r"""\times 2/3 {gis8 cis e gis, cis e gis, cis e gis, cis e gis, cis e gis, cis e gis, cis e gis, cis e a, cis e a, cis e a, d fis a, d fis
gis, bis fis' gis, cis e gis, cis dis fis, bis dis e, gis cis gis cis e gis, cis e gis, cis e gis, dis' fis gis, dis' fis gis, dis' fis gis, dis' fis
gis, cis e gis, cis e a, cis fis a, cis fis gis, b e gis, b e a, b dis a b dis gis, b e gis, b e gis, b e gis, b e}"""
MOON_LOW = "<cis cis,>1 <b b,> <a a,>2 <fis fis,> <gis gis,> <gis gis,> <cis gis cis,>1 <bis gis bis,> <cis cis,>2 <fis, fis,> <b b,> <b b,> <e e,>1"

CLAIR_TOP = r"""r8 <f af> <f' af>~ <f af>4. <df f>4.~ <df f>8 <c ef> <df f> <c ef>2.~ <c ef>8 <bf df> <c ef> \times 3/2 {df f~} \times 3/2 {f df~}
<df>8 <af c> <bf df> <af c>2.~ c8 bf c bf ef bf af bf af~ af8 gf af gf4. f4.~ f8 f gf f bf f ef f ef~ ef8 df ef df4. c4. r8 <f, af>4 <f'' af>2."""
CLAIR_IN = "s8*9 s8*9 s4. bf'2.~ bf8 s1 gf2. gf4. ef2. ef4. df2.~ df4. bf2. af4. s8*9"
CLAIR_UP = "r8 <f af>4~ <f af>2. <gf bff>2.~ <gf bff>4. <f af>2.~ <f af>4. <ef gf>2.~ <ef gf>4. ef2. ef4. df2. c4. bf2.~ bf4. af2. gf4. s8*9"
CLAIR_LOW = r"s8*9 s8*9 s8*9 s8*9 df2. c4. bf2. a4. af2. gf4. f2. \times 3/2 {ef8 af,} <df, af'>8 <f' af> <f' af>~ <f af>2."

GYM_TOP = """r2. r2. r2. r2. s4 fis a g fis cis b cis d a2. fis2.~ fis2.~ fis2.~ fis2. s4 fis' a g fis cis b cis d a2. cis2. fis2. e,2.~ e2.~ e2. a4 b c e d b d c b
d2.~ d2 d4 e f g a c, d e d b d2.~ d2 d4 g2. fis2. b,4 a b cis d e cis d e fis,2. <c' a e c>2. <d a fis d>2."""
GYM_MID = ("r4 <fis d b>2 r4 <fis cis a>2 " * 8 + """r4 <fis cis a>2 r4 <fis d b>2 r4 <b, g>2 r4 <g' d b>2 r4 <d a f>2 r4 <e c a>2 r4 <e b g>2 r4 <e b g d>2 r4 <d a e c>2 r4 <d a fis c>2
r4 <f c a>2 r4 <e c a>2 r4 <e b g d>2 r4 <d a e c>2 r4 <d a fis c>2 e4\\rest <g e b>2 e4\\rest <fis cis a>2 d4\\rest <fis d b>2 d4\\rest <a' e cis>2 d,4\\rest <a' fis cis a>2 a,4\\rest <d a>4 <g d b>""")
GYM_LOW = "g2. d2. " * 8 + "fis2. b,2. e2. e2. d2. a2. " + "d2. " * 9 + "e2. fis2. b,2. e2. e2. e2. <g' a,>2. <d a d,>2."

PIECES = [
    dict(id="elise", title="Für Elise", by="Beethoven, 1810", shelf="Classical", tempo=68, meter="3/8", key="Am", why="The first two phrases and the middle strain, as written.",
         where="the rising arpeggios bend into gold on the way to the next bar; the theme is untouched", inst=dict(up="sampler/grand_piano(release_mul=.2)", low="sampler/grand_piano(release_mul=.2)"),
         level=dict(up=-19.5, low=-23), mood="balanced", ring=dict(low=1.0),
         voices=dict(up=(lily(ELISE_UP), .56), low=(lily(ELISE_LOW), .42)), theme=["up"], bendable={"up": (3, 4, 7, 17, 18, 21)}, bars=23,
         chords="N.C.:2 Am E Am:3 E Am C G Am E:4 Am E Am:3 E Am", gold="1.5-.75: 3 17 21; 1.5-.5: 4 7 18", pulse="1.5-.25: 10 11 12; 1.5-.25: 9 19"),
    dict(id="moonlight", title="Moonlight Sonata", by="Beethoven, 1801", shelf="Classical", tempo=54, meter="4/4", key="C#m", why="The opening nine bars of the first movement, as written.",
         where="the last two notes of a triplet, before the harmony moves", inst=dict(top="sampler/yamaha_piano", mid="sampler/yamaha_piano", low="sampler/yamaha_piano"),
         level=dict(top=-20.5, mid=-21.5, low=-23), mood="balanced", ring=dict(mid=1.0),
         voices=dict(top=(lily(MOON_TOP, 60), .5), mid=(lily(MOON_MID, 60), .4), low=(lily(MOON_LOW, 48), .4)), theme=["top"], bendable={}, bars=9,
         chords="C#m C#m/B A:0.5 D/F#:0.5 G#7:0.25 C#m/G#:0.25 G#sus4:0.25 G#7:0.25 C#m G#7/C C#m:0.5 F#m:0.5 E/B:0.5 B7:0.5 E",
         gold="4-.6667: 1 2 3 4 5 6 8; 2-.3333: 3 7 8; 4-.3333: 7; 2-.6667: 5", pulse=""),
    dict(id="clair", title="Clair de Lune", by="Debussy, 1905", shelf="Classical", tempo=66, meter="9/8", key="Db", why="The opening, up to the return of the first chord, as written.",
         where="an inner chord touched softly on the last eighth, under the held melody", inst=dict(top="sampler/steinway_piano", inner="sampler/steinway_piano", tenor="sampler/steinway_piano", low="sampler/steinway_piano"),
         level=dict(top=-19.5, inner=-24, tenor=-22.5, low=-23), mood="balanced", ring={},
         voices=dict(top=(lily(CLAIR_TOP, 60), .48), inner=(lily(CLAIR_IN, 60), .4), tenor=(lily(CLAIR_UP, 60), .4), low=(lily(CLAIR_LOW, 60), .4)), theme=["top"], bendable={}, bars=9,
         chords="Db Cdim7/Gb Db/F Ab9/Eb Ebm7/Db Ebm/Bb Bbm7/Ab Db/F:0.6666667 Ab:0.3333333 Db", gold="", pulse="4.5-.5: 2 3 4 5 6 7 8; 3-.5: 1 8; 1.5-.5: 4 6"),
    dict(id="gymnopedie", title="Gymnopédie No. 1", by="Satie, 1888", shelf="Classical", tempo=80, meter="3/4", key="D", why="The whole first half, as written.",
         where="the chord is touched once more, in gold, on the last eighth of the bar", inst=dict(top="sampler/grand_piano(release_mul=.25)", chord="sampler/grand_piano(release_mul=.25)", low="sampler/grand_piano(release_mul=.25)"),
         level=dict(top=-19.5, chord=-22, low=-23), mood="balanced", ring={},
         voices=dict(top=(lily(GYM_TOP, 72), .5), chord=(lily(GYM_MID, 60), .4), low=(lily(GYM_LOW, 48) + [(109.0, 1.0, (47,)), (110.0, 1.0, (52,))], .42)), theme=["top"], bendable={}, bars=39,
         chords="Gmaj7 Dmaj7 " * 8 + "F#m Bm Em Em7 Dm Am Em/D Em7/D Am7/D D7 F/D Am/D Em7/D Am7/D D7 Em F#m Bm A/E F#m/E Em7 Am D",
         gold="", pulse="3-.5: 1 2 3 4 5 6 8 9 10 11 12 13 14 16 17 18 19 20 21 23 24 25 26 28 29 30 31 32 33 35 36 37 38; 3-.5: 7 15 22 27 34"),
]


# ------------------------------------------------------------------------------------------------- golden windows
def _options(x: str, y: str):
    """Golden chords that could pass between two chords: the engine's, the projections, then any near one."""
    from songmap.reharm import golden as G
    out = []
    if x != y:
        out += [(k, s, b) for k, s, b in G._between(x, y) if len(s) == 1]
    for p, kind, base in ((G.projection(x), "colour" if x != y else "neighbour", 1.3), (G.projection(y), "approach", 1.1)):
        if p and (kind != "approach" or x != y):
            out.append((kind, (p,), base))
    names = [a + n for n in ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B") for a in ("", "^", "v")]
    now, then = G.steps_of(G.simple(x)), G.steps_of(G.simple(y))
    for r in names:
        c = G.steps_of(r + "g")
        far = sum(min(G.apart(a, b) for b in now) for a in c) + sum(min(G.apart(a, b) for b in then) for a in c)
        if far <= 12:
            out.append(("near", (r + "g",), .9 - .05 * far))
    return out


def choose(t: dict):
    from songmap.reharm import golden as G
    from songmap.reharm.leadsheet import LeadSheet, Tone
    from songmap.theory.harmony import parse_progression
    from familiar import DEVICE
    bb = t["meter"][0] * 4 / t["meter"][1]
    spans, beat = [], 0.0
    for c, d in parse_progression(t["chords"], bb, 1):
        spans.append((beat, d, c.symbol if c else "N.C."))
        beat += d
    if abs(beat - t["bars"] * bb) > 1e-3:
        raise ValueError(f"{t['id']}: chords last {beat / bb:.2f} bars, the piece {t['bars']}")
    out, missed, last = [], [], None
    for mode in ("gold", "pulse"):
        for item in filter(None, (x.strip() for x in t[mode].split(";"))):
            m = DEVICE.fullmatch(item)
            stop, each = float(m[1]), float(m[2])
            for bar in (int(x) for x in m[5].split()):
                end = (bar - 1) * bb + stop
                start = end - each
                x = next(s for a, d, s in spans if a <= end - 1e-3 < a + d)
                y = next((s for a, d, s in spans if a <= end + 1e-3 < a + d), None)
                if y is None or "N.C." in (x, y) or any(p < end + 1e-6 and start < q + 1e-6 for p, q, _, _ in out):
                    missed.append(f"bar {bar}: no room")
                    continue
                loose = bar in t["bendable"].get("up", ())                # here the arpeggio is accompaniment, not theme
                tones = [Tone(b, d, float(p)) for v in t["theme"] if not loose for b, d, ps in t["voices"][v][0] for p in ps]
                sheet = LeadSheet(t["title"], t["meter"], t["key"], t["bars"], tones, [(a, s) for a, _, s in spans], float(t["tempo"]))
                found = []
                for kind, syms, base in _options(x, y):
                    mv = G._try(sheet, kind, syms, each, end, y, base, False)
                    if mv:
                        found.append((mv.score - (.4 if syms == last else 0), kind, syms))
                if not found:
                    missed.append(f"bar {bar} ({x} to {y}): the theme leaves no room")
                    continue
                _, kind, syms = max(found)
                last = syms
                out.append((start, end, syms, kind + ("/pulse" if mode == "pulse" else "")))
    return spans, sorted(out), missed, bb


def voices_of(t: dict, gold, bb: float) -> dict[str, list]:
    from songmap.parse.clip import ClipNote
    from songmap.reharm.golden import apart, pc, steps_of
    out = {}
    for part, (notes, vel) in t["voices"].items():
        top = max(p for _, _, ps in notes for p in ps)
        low = min(p for _, _, ps in notes for p in ps)
        mine = []
        for b, d, ps in notes:
            v = vel + (.1 * (max(ps) - low) / max(top - low, 1) if part in t["theme"] else 0) + (.04 if abs(b % bb) < 1e-6 else 0)
            d = max(d, t["ring"].get(part, 0))
            bar = int((b + 1e-6) // bb) + 1
            pitches = tuple(float(p) for p in ps)
            for s, e, syms, kind in gold:
                tones = steps_of(syms[0])
                bend = part not in t["theme"] or bar in t["bendable"].get(part, ())
                if s - 1e-6 <= b < e - 1e-6 and bend and "pulse" not in kind:
                    pitches = tuple(min((p + k / 3 for k in range(-9, 10) if round((p + k / 3) * 3) % 36 in tones), key=lambda q: abs(q - p)) for p in pitches)
                    v *= .85
                    d = min(d, e - b)
                elif b < s - 1e-6 < b + d and (any(apart(pc(p), c) in (1, 2) for p in pitches for c in tones)
                                               or "pulse" in kind and part in t.get("touch", ("chord", "tenor", "inner"))):
                    d = min(d, s - b)
                elif s - 1e-6 <= b < e - 1e-6 and any(apart(pc(p), c) in (1, 2) for p in pitches for c in tones):
                    d = 0.0 if part not in t["theme"] else d
            if d > .04:
                mine.append(ClipNote(beat=b, dur=d, pitches=pitches, vel=round(v, 3)))
        out[part] = mine
    touch = [p for p in ("chord", "tenor", "low") if p in out][0]
    for s, e, syms, kind in gold:
        if "pulse" in kind:                                             # touched softly in the register of the accompaniment
            near = [p for n in out[touch] for p in n.pitches if s - 4 <= n.beat < s + 1e-6] or [55.0]
            mid = min(max(sum(near) / len(near), 52.0), 64.0)
            tones = sorted(min((q for q in (c / 3 + 12 * k for k in range(3, 8))), key=lambda q: abs(q - mid)) for c in {x for x in steps_of(syms[0].split("/")[0])})
            out[touch].append(ClipNote(beat=s, dur=e - s, pitches=tuple(tones), vel=.27))
    return {k: sorted(v, key=lambda n: n.beat) for k, v in out.items()}


def compose(t: dict, versions) -> tuple[str, dict]:
    from songmap.parse.clip import write_notes
    from familiar import gilded, timed
    spans, gold, missed, bb = choose(t)
    head = [f"# {t['title']} ({t['by']}), as written, then with golden chords.", f"# {t['why']}", f"# Gold: {t['where']}",
            "# Notes read from the Mutopia Project edition named in tools/familiar_classical.py, which made this score."]
    defs, form, facts = [], [], {}
    for ver in versions:
        g = gold if ver == "golden" else []
        prog = gilded(spans, g)
        facts[ver] = {"progression": prog, "gold": g, "missed": missed if g else []}
        if g:
            head += [f"#   bar {s / bb + 1:5.2f}  {k:14} {' - '.join(sy)}" for s, _, sy, k in g]
        line = []
        for part, notes in voices_of(t, g, bb).items():
            defs.append(f'{ver}_{part} = {{notes: "{write_notes(notes, bars=t["bars"], beats_per_bar=bb)}"}}')
            line.append(f"{part}:{ver}_{part}")
        row, prev = [], 0.0
        for a, d, sym in timed(prog):
            e = round((a + d) / bb, 8)
            row.append(f"{sym}:{e - prev:.8f}".rstrip("0").rstrip("."))
            prev = e
        form.append(f'{ver} {t["bars"]} | {" ".join(line)} chords="{" ".join(row)}" dyn=mp')
    head.append(f'song "{t["title"]}" {t["tempo"]:g} {t["meter"][0]}/{t["meter"][1]} {t["key"]} fps=30 seed={t["number"] + 60} tail=4 mood={t["mood"]} tuning=36edo')
    head.append("inst " + " ".join(f"{k}={v}" for k, v in t["inst"].items()))
    mix = " | ".join(f"{p} 0 hall=.2" for p in t["inst"])
    return "\n".join(head + defs + form + ["mix " + mix, "master standard lufs=-18 glue=none"]) + "\n", facts
