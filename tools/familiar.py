"""Fifteen familiar pieces, each plain and with a little gold: the chords of eleven modern songs under new melodies, and
four classical piano pieces (tools/familiar_classical.py holds their notes).

    .venv/Scripts/python tools/familiar.py                write, render and describe all of them
    .venv/Scripts/python tools/familiar.py africa --draft  write and check those named "africa", no audio
    .venv/Scripts/python tools/familiar.py --page          the listening page's data only

songs/familiar/tracks.txt holds the music. Every song has its own sections, parts and figures (figure characters: see
tools/progressions.py). `gold` names where the golden chords go, following the composing guide (short, off the beat, quiet,
right before a Western chord):

    "4-.5: 1 3"        in bars 1 and 3, a golden chord that ends at beat 4 (the barline) and lasts half a beat
    "4-.25x2: all"     two golden chords of a 16th each, ending at the barline, in every bar
    "2-.5: 5"          ending in mid-bar: before a new chord there, or out of a held chord and back into it
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import progressions as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "songs" / "familiar"
RENDERS = OUT / "renders"
VERSIONS = ("plain", "golden")
HALL = {"lead": .2, "answer": .22, "bass": .03, "pad": .26}


def tracks() -> list[dict]:
    import yaml
    from familiar_classical import PIECES
    out = yaml.safe_load((OUT / "tracks.txt").read_text(encoding="utf-8")) + [dict(x) for x in PIECES]
    for n, t in enumerate(out, 1):
        t["number"], t["name"] = n, f"{n:02d}_{t['id']}"
        t["meter"] = tuple(int(x) for x in str(t["meter"]).split("/"))
    return out


# ------------------------------------------------------------------------------------------------- the music as data
def melody_of(text: str, bb: float, name: str):
    from songmap.parse.notes import parse_motif
    return parse_motif(text, octave=4, beats_per_bar=bb, name=name)


def layout(t: dict):
    """(chord spans [(beat, beats, symbol)], sections [(start, end, section)], melodic notes {part: [(beat, dur, pitch)]})."""
    from songmap.theory.harmony import parse_progression
    bb = t["meter"][0] * 4 / t["meter"][1]
    spans, secs, tunes, at = [], [], {}, 0.0
    for s in t["sections"]:
        end = at + s["bars"] * bb
        prog, beat = parse_progression(s["chords"], bb, 1), at
        while beat < end - 1e-6:
            for c, d in prog:
                spans.append((beat, d, c.symbol if c else "N.C."))
                beat += d
        if abs(beat - end) > 1e-6:
            raise ValueError(f"{t['id']} {s['name']}: the chords end {beat - end:g} beats late")
        for part, text in s["parts"].items():
            if text.startswith("="):
                evs = melody_of(text[1:].strip(), bb, f"{t['id']} {s['name']} {part}")
                if evs.length > s["bars"] * bb + 1e-6:
                    raise ValueError(f"{t['id']} {s['name']} {part}: {evs.length / bb:.2f} bars of notes for {s['bars']}")
                tunes.setdefault(part, []).extend((at + e.beat, e.dur, tuple(float(x) for x in e.pitches)) for e in evs if e.pitches)
        secs.append((at, end, s))
        at = end
    return spans, secs, tunes


def sheet_of(t: dict, spans, tunes):
    from songmap.reharm.leadsheet import LeadSheet, Tone
    bb = t["meter"][0] * 4 / t["meter"][1]
    total = spans[-1][0] + spans[-1][1]
    tones = sorted((Tone(b, d, p) for notes in tunes.values() for b, d, ps in notes for p in ps), key=lambda x: x.beat)
    return LeadSheet(t["title"], t["meter"], t["key"], round(total / bb), tones, [(a, s) for a, _, s in spans], float(t["tempo"]))


# ------------------------------------------------------------------------------------------------- the gold
DEVICE = re.compile(r"([\d.]+)-([\d.]+)(?:x(\d))?(?:=(\S+))?\s*:\s*(.+)")


def choose_gold(t: dict, sheet, spans, secs, tunes) -> tuple[list, list[str]]:
    """[(start, end, symbols, kind)] and what could not be placed."""
    from songmap.reharm import golden as G
    bb, out, missed, last = sheet.bar_beats, [], [], None
    for a0, b0, s in secs:
        for item in (s.get("gold") or "").split(";"):
            if not item.strip():
                continue
            m = DEVICE.fullmatch(item.strip())
            if not m:
                raise ValueError(f"{t['id']}: gold '{item}' not understood")
            stop, each, n = float(m[1]), float(m[2]), int(m[3] or 1)
            bars = range(1, s["bars"] + 1) if m[5].strip() == "all" else [int(x) for x in m[5].split()]
            for bar in bars:
                end = a0 + (bar - 1) * bb + stop
                x = next(sym for a, d, sym in spans if a <= end - 1e-3 < a + d)
                y = next((sym for a, d, sym in spans if a <= end + 1e-3 < a + d), None)
                if y is None or any(p < end + 1e-6 and end - each * n < q + 1e-6 for p, q, _, _ in out):      # (an ordinary chord must come between)
                    missed.append(f"{s['name']} bar {bar}: overlap")
                    continue
                opts, p = [], G.projection(x)
                arrives = any(abs(a - end) < 1e-3 for a, _, _ in spans)
                if m[4]:
                    opts = [("written", tuple(m[4].split(",")), 3.0)]
                else:
                    if arrives and x != y:
                        opts = list(G._between(x, y))
                    if p and not (arrives and p == y):
                        opts.append(("colour" if arrives and x != y else "neighbour", (p,), 1.3))
                        q = G.projection(y)
                        if arrives and x != y and q and q != p:
                            opts.append(("approach", (q,), 1.1))                  # the golden shade of the chord to come
                found = []
                for kind, syms, base in opts:
                    if len(syms) == n or len(syms) == 1:
                        mv = G._try(sheet, kind, syms, each * n / len(syms), end, y, base + (.5 if len(syms) == n else 0), False)
                        if mv:
                            found.append((mv.score - (.5 if syms == last else 0), kind, syms))
                if not found:                                         # let the tune breathe: a held note ends where the gold begins
                    start = end - each * n
                    cut = {i: replace(x, dur=start - x.beat) for i, x in enumerate(sheet.melody) if x.beat <= start - .5 + 1e-6 and x.end > start + 1e-6}
                    if cut:
                        shorter = replace(sheet, melody=[cut.get(i, x) for i, x in enumerate(sheet.melody)])
                        for kind, syms, base in opts:
                            if len(syms) in (n, 1):
                                mv = G._try(shorter, kind, syms, each * n / len(syms), end, y, base + (.5 if len(syms) == n else 0), False)
                                if mv:
                                    found.append((mv.score - (.5 if syms == last else 0), kind, syms))
                        if found:
                            sheet = shorter
                            for notes in tunes.values():
                                for i, (bt, du, pp) in enumerate(notes):
                                    if bt <= start - .5 + 1e-6 and bt + du > start + 1e-6:
                                        notes[i] = (bt, start - bt, pp)
                if not found:
                    missed.append(f"{s['name']} bar {bar} ({x} to {y}): the melody leaves no room")
                    continue
                _, kind, syms = max(found)
                last = syms
                out.append((end - each * n, end, syms, kind))
    return sorted(out), missed


def gilded(spans, gold) -> list[tuple[str, float]]:
    """The progression with the golden chords in it."""
    out = []
    for a, d, sym in spans:
        at = a
        for s, e, syms, _ in gold:
            if a - 1e-6 < e - 1e-3 < a + d:
                if s > at + 1e-6:
                    out.append((sym, s - at))
                out += [(x, (e - s) / len(syms)) for x in syms]
                at = e
        if a + d > at + 1e-6:
            out.append((sym, a + d - at))
    return out


def timed(prog):
    at, out = 0.0, []
    for sym, d in prog:
        out.append((at, d, sym))
        at += d
    return out


# ------------------------------------------------------------------------------------------------- the score
def soften(notes, gold, by: float):
    return [replace(n, vel=round(n.vel * by, 3)) if any(s - 1e-6 <= n.beat < e - 1e-6 for s, e, _, _ in gold) else n for n in notes]


def clear(notes, prog, gold):
    """Notes held into a golden chord that would rub against it are released just before it."""
    from songmap.reharm.golden import apart, pc, steps_of
    chords, out = timed(prog), []
    for n in notes:
        for a, d, sym in chords:
            if not any(s - 1e-6 <= a < e - 1e-6 for s, e, _, _ in gold) or n.beat >= a + d - 1e-6 or n.beat + n.dur <= a + 1e-6:
                continue
            if any(apart(pc(p), c) in (1, 2) for p in n.pitches for c in steps_of(sym)):
                n = replace(n, dur=max(0.0, a - n.beat))
        if n.dur > .05:
            out.append(n)
    return out


def parts_of(t: dict, prog, spans, secs, tunes, gold) -> dict[str, list]:
    from songmap.parse.clip import ClipNote
    from songmap.theory.harmony import Chord
    bb = t["meter"][0] * 4 / t["meter"][1]
    secspans = [(a, b) for a, b, _ in secs]
    out: dict[str, list] = {}
    for part, use in t["inst"].items():
        if part in tunes:
            ps = [p for _, _, pp in tunes[part] for p in pp]
            lo, hi = min(ps), max(ps)
            out[part] = [ClipNote(beat=b, dur=d, pitches=pp, vel=round(.48 + .1 * (max(pp) - lo) / max(hi - lo, 1) + (.05 if abs(b % bb) < 1e-6 else 0), 3))
                         for b, d, pp in tunes[part]]
            continue
        figs = tuple(s["parts"].get(part) for _, _, s in secs)
        if part == "bass":
            floor = P.reach(use, 28, 45)[0]
            if t.get("bassgold", "hold") == "strike":
                segs = P.voiced(prog)
                out[part] = soften(P.bass_part(segs, figs, secspans, bb, Chord.parse, floor), gold, .8)
            else:                                                     # the old bass rings on under the golden chord, where it can
                segs = P.voiced([(s, d) for _, d, s in spans])
                out[part] = clear(P.bass_part(segs, figs, secspans, bb, Chord.parse, floor), prog, gold)
            continue
        lo, hi = t.get("range", {}).get(part, (52, 70))
        segs = P.voiced(prog, *P.reach(use, lo, hi))
        if part in t.get("rest", ["pad"]):                            # silent while a golden chord passes
            segs = [x for x in segs if not any(s - 1e-6 <= x[0] < e - 1e-6 for s, e, _, _ in gold)]
        out[part] = soften(P.comp_part(segs, figs, secspans, bb), gold, float(t.get("soft", .72)))
    return out


def compose(t: dict, versions=VERSIONS) -> tuple[str, dict]:
    """(score text, {version: {progression, gold}})."""
    from songmap.parse.clip import write_notes
    if "voices" in t:
        from familiar_classical import compose as classical
        return classical(t, versions)
    bb = t["meter"][0] * 4 / t["meter"][1]
    spans, secs, tunes = layout(t)
    sheet = sheet_of(t, spans, tunes)
    gold, missed = choose_gold(t, sheet, spans, secs, tunes)
    head = [f"# {t['title']} ({t['by']}): its chords, under a new melody; plain, then with golden chords.", f"# {t['why']}", f"# Gold: {t['where']}",
            "# Made by tools/familiar.py from songs/familiar/tracks.txt; edit it there."]
    defs, form, facts = [], [], {}
    for ver in versions:
        g = gold if ver == "golden" else []
        prog = gilded(spans, g)
        facts[ver] = {"progression": prog, "gold": g, "missed": missed if g else []}
        parts = parts_of(t, prog, spans, secs, tunes, g)
        if g:
            head += [f"#   bar {s / bb + 1:5.2f}  {k:9} {' - '.join(sy)}" for s, _, sy, k in g]
        chords = timed(prog)
        for a, b, s in secs:
            line = []
            for part, notes in parts.items():
                mine = [replace(n, beat=n.beat - a, dur=min(n.dur, b - n.beat)) for n in notes if a - 1e-6 <= n.beat < b - 1e-6]
                if mine:
                    name = f"{ver}_{s['name']}_{part}"
                    defs.append(f'{name} = {{notes: "{write_notes(mine, bars=s["bars"], beats_per_bar=bb)}"}}')
                    line.append(f"{part}:{name}")
            if s.get("drums"):
                lanes = []
                for lane, pat in s["drums"].items():
                    bars = [x.strip() for x in pat.split("|")]
                    row = [bars[i % len(bars)] for i in range(s["bars"])]
                    if lane in (s.get("fill") or {}):
                        row[-1] = s["fill"][lane]
                    lanes.append(f'{lane}: "{" | ".join(row)}"')
                for lane, pat in (s.get("fill") or {}).items():
                    if lane not in s["drums"]:
                        lanes.append(f'{lane}: "{" | ".join(["." * len(pat)] * (s["bars"] - 1) + [pat])}"')
                line.append("drums:{" + ", ".join(lanes) + "}")
            row, prev = [], 0.0
            for x, d, sym in chords:                                  # round where chords end: errors must not add up
                lo, hi = max(x, a), min(x + d, b)
                if hi > lo + 1e-6:
                    e = round((hi - a) / bb, 8)
                    row.append(f"{sym}:{e - prev:.8f}".rstrip("0").rstrip("."))
                    prev = e
            form.append(f'{ver}_{s["name"]} {s["bars"]} | {" ".join(line)} chords="{" ".join(row)}" dyn={s.get("dyn", "mf")}' + (f" swing={t['swing']}" if t.get("swing") else ""))
    head.append(f'song "{t["title"]}" {t["tempo"]:g} {t["meter"][0]}/{t["meter"][1]} {t["key"]} fps=30 seed={t["number"] + 60} tail=3 mood={t.get("mood", "balanced")} tuning=36edo')
    head.append("inst " + " ".join(f"{k}={v}" for k, v in t["inst"].items()))
    if t.get("kit"):
        head.append("kit " + P.KITS[t["kit"]])
    mix = [f"{p} 0 hall={t.get('hall', {}).get(p, HALL.get(p, .14))}" for p in t["inst"]] + (["drums 0 hall=.05"] if t.get("kit") else [])
    return "\n".join(head + defs + form + ["mix " + " | ".join(mix), "master standard lufs=-18 glue=none"]) + "\n", facts


def build(t: dict, draft: bool, jobs) -> dict:
    from songmap.export import qa
    from songmap.export.wav import write_mp3, write_wav24
    from songmap.gui.project import parse_text
    from songmap.listen import listen_file
    from songmap.reharm import score
    from songmap.render import RenderCache, render
    t0 = time.perf_counter()
    text, facts = compose(t)
    target = {"lead": -19.0, "answer": -21.0, "bass": -22.0, "pad": -28.0, "drums": -25.0, **{p: -21.5 for p in t["inst"] if p not in ("lead", "answer", "bass", "pad")}, **t.get("level", {})}
    if not draft:
        text = score.balance(text, workers=jobs, target=target)
    path = OUT / f"{t['name']}.sm"
    path.write_text(text, encoding="utf-8", newline="\n")
    rep = listen_file(str(path))
    bb = t["meter"][0] * 4 / t["meter"][1]
    total = sum(d for _, d in facts["plain"]["progression"])
    g = facts["golden"]["gold"]
    pulse = 1.5 if t["meter"][1] == 8 and t["meter"][0] % 3 == 0 else 1.0        # what counts as "on the beat"
    info = {"name": t["name"], **{k: t.get(k, "") for k in ("title", "by", "shelf", "why", "where")}, "tempo": t["tempo"], "key": t["key"], "bars": round(total / bb),
            "beat": 60 / t["tempo"], "bar": bb * 60 / t["tempo"], "rubs": len(score.rubs(text)), "problems": rep.counts()["problem"], "missed": facts["golden"]["missed"],
            "versions": {v: {"progression": f["progression"], "golden": [[a, b] for a, b, _, _ in f["gold"]], "moments": len(f["gold"]), "kinds": [k for *_, k in f["gold"]],
                             "share": round(sum(b - a for a, b, _, _ in f["gold"]) / total, 3), "bends": 0} for v, f in facts.items()},
            "offbeat": sum(abs(a % bb / pulse - round(a % bb / pulse)) > 1e-3 for a, *_ in g), "downbeat": sum(abs(a % bb) < 1e-3 for a, *_ in g),
            "longest": round(max((b - a for a, b, _, _ in g), default=0) * 60 / t["tempo"], 2)}
    info["findings"] = [f for f in rep.text().splitlines() if f.strip().startswith("problem")]
    if not draft:
        mix = next(x for x in text.splitlines() if x.startswith("mix "))
        cache, done, info["audio"] = RenderCache(), {}, {}
        (RENDERS / t["name"]).mkdir(parents=True, exist_ok=True)
        for v in VERSIONS:
            one, _ = compose(t, (v,))
            one = "\n".join(mix if x.startswith("mix ") else x for x in one.splitlines()) + "\n"
            done[v] = render(parse_text(one, f"{t['name']}.sm"), note_cache=cache, workers=jobs)
        quietest = min(qa.lufs(r.audio) for r in done.values())          # an A/B must not be decided by loudness
        for v, r in done.items():
            r.audio = r.audio * 10 ** ((quietest - qa.lufs(r.audio)) / 20)
            wav = RENDERS / t["name"] / f"{v}.wav"
            write_wav24(str(wav), r.audio)
            write_mp3(str(wav.with_suffix(".mp3")), str(wav))
            wav.unlink()
            info["audio"][v] = {"lufs": round(float(qa.lufs(r.audio)), 1), "seconds": round(len(r.audio) / 48000, 2),
                                "stems": {k: round(float(qa.lufs(s)), 1) for k, s in r.stems.items() if k in target}}
        (RENDERS / t["name"] / "info.json").write_text(json.dumps(info), encoding="utf-8")
    info["took"] = round(time.perf_counter() - t0, 1)
    return info


def page() -> None:
    infos = [json.loads(f.read_text(encoding="utf-8")) for t in tracks() if (f := RENDERS / t["name"] / "info.json").exists()]
    RENDERS.mkdir(parents=True, exist_ok=True)
    (RENDERS / "tunes.js").write_text("window.TUNES = " + json.dumps(infos, ensure_ascii=False) + ";\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*")
    ap.add_argument("--draft", action="store_true", help="write and check the scores without rendering")
    ap.add_argument("--page", action="store_true")
    ap.add_argument("--jobs", default="auto")
    args = ap.parse_args()
    bad = 0
    for t in ([] if args.page else tracks()):
        if args.only and not any(o in t["id"] for o in args.only):
            continue
        try:
            i = build(t, args.draft, args.jobs if args.jobs == "auto" else int(args.jobs))
        except Exception as e:                                        # noqa: BLE001  (report it and go on with the others)
            bad += 1
            print(f"!! {t['name']}: {type(e).__name__}: {e}", flush=True)
            continue
        g = i["versions"]["golden"]
        print(f"{i['name']:20} {i['bars']:2} bars {i['bars'] * i['bar']:4.0f}s  gold {g['moments']:2} ({100 * g['share']:2.0f}%) off-beat {i['offbeat']:2} down {i['downbeat']} longest {i['longest']}s "
              f"rubs {i['rubs']} problems {i['problems']} {[a['lufs'] for a in i['audio'].values()] if 'audio' in i else ''} {i['took']}s", flush=True)
        for f in i["missed"] + i["findings"]:
            print("      " + f[:170])
    if not args.draft:
        page()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
