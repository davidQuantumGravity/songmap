"""Fifteen tunes, each as written and with golden harmony: scores, audio and an A/B listening page.

    .venv/Scripts/python tools/golden_reharm.py LEADSHEETS        all of them
    .venv/Scripts/python tools/golden_reharm.py LEADSHEETS danny  those whose name contains "danny"
    .venv/Scripts/python tools/golden_reharm.py --page            the page only

LEADSHEETS is a folder of MusicXML lead sheets (not in the repository; these came from OpenEWLD v0.1). Scores go to
songs/golden_reharm/, audio and the page's data to songs/golden_reharm/renders/ (not committed). Listen at
songs/golden_reharm/ with tools/serve_music.py.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "songs" / "golden_reharm"
RENDERS = OUT / "renders"

# lead sheet | title | by, year composed | shelf | bars | style | tempo | last bar's chord, where the sheet has a turnaround
TUNES = """
Sweet_Georgia_Brown      | Sweet Georgia Brown          | Bernie, Pinkard & Casey, 1925          | Jazz      | 1-32       | swing   | 132 | F
Nobody_Knows_You         | Nobody Knows You When You're Down and Out | Cox, 1923                 | Jazz      | 17-34      | torch   | 72  |
Aint_Misbehavin          | Ain't Misbehavin'            | Waller, Brooks & Razaf, 1929           | Jazz      | 1-26       | swing   | 104 |
Embraceable_You          | Embraceable You              | Gershwin, published 1930               | Jazz      | 1-30,33-34 | pop     | 72  |
It_Had_to_Be_You         | It Had to Be You             | Isham Jones, 1924                      | Jazz      | 18-45,49-51 | song   | 100 |
Rêverie                  | Rêverie                      | Debussy, 1890                          | Classical | 33-56      | waltz   | 72  |
O_mio_babbino_caro       | O mio babbino caro           | Puccini, 1918                          | Classical | 1-27       | chamber | 72  |
Hungarian_Dance          | Hungarian Dance No. 5        | Brahms, 1869                           | Classical | 1-34       | chamber | 84  |
My_Blue_Heaven           | My Blue Heaven               | Donaldson, 1927                        | Pop       | 1-32       | swing   | 112 | Eb
Always_Chasing_Rainbows  | I'm Always Chasing Rainbows  | Carroll, after Chopin, 1918            | Pop       | 1-32       | song    | 80  | G
Ol_Man_River             | Ol' Man River                | Kern, 1927                             | Pop       | 1-30,33-34 | ballad  | 72  |
Skye_Boat                | The Skye Boat Song           | Scottish traditional                   | Folk      | 1-32,1-16  | waltz   | 96  |
Swing_Low                | Swing Low, Sweet Chariot     | spiritual                              | Folk      | 1-26       | hymn    | 72  |
Motherless               | Motherless Child             | spiritual                              | Folk      | 1-20       | torch   | 66  |
Danny_Boy                | Danny Boy                    | Irish traditional (Londonderry Air)    | Folk      | 1-33       | ballad  | 66  |
"""


def tunes() -> list[dict]:
    keys = ("sheet", "title", "by", "shelf", "bars", "style", "tempo", "end")
    return [dict(zip(keys, (x.strip() for x in line.split("|")))) for line in TUNES.strip().splitlines()]


def slug(title: str) -> str:
    s = title.lower().replace("ê", "e").replace("'", "")
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def build(tune: dict, folder: Path, jobs) -> dict:
    from songmap.arrange.expand import expand
    from songmap.export import qa
    from songmap.export.wav import write_mp3, write_wav24
    from songmap.gui.project import parse_text
    from songmap.listen import listen_file
    from songmap.reharm import leadsheet, score
    from songmap.render import RenderCache, render

    t0 = time.perf_counter()
    name = slug(tune["title"])
    sheet = leadsheet.load(str(folder / (tune["sheet"] + ".mxl"))).cut(tune["bars"], tune["end"] or None)
    sheet.title = tune["title"]
    tempo = float(tune["tempo"])
    text, plans = score.write(sheet, tune["style"], tempo=tempo, source=f"{tune['by']}. Bars {tune['bars']} of the OpenEWLD lead sheet.")
    text = score.balance(text, workers=jobs)
    path = OUT / f"{name}.sm"
    path.write_text(text, encoding="utf-8", newline="\n")
    mix = next(x for x in text.splitlines() if x.startswith("mix "))
    cache, audio = RenderCache(), {}
    (RENDERS / name).mkdir(parents=True, exist_ok=True)
    for lv in score.LEVELS:                                  # one file per version, all the same length and loudness
        one, _ = score.write(sheet, tune["style"], tempo=tempo, levels=(lv,))
        one = "\n".join(mix if x.startswith("mix ") else x for x in one.splitlines()) + "\n"
        r = render(parse_text(one, f"{name}.sm"), note_cache=cache, workers=jobs)
        wav = RENDERS / name / f"{lv}.wav"
        write_wav24(str(wav), r.audio)
        write_mp3(str(wav.with_suffix(".mp3")), str(wav))
        wav.unlink()
        audio[lv] = {"lufs": round(float(qa.lufs(r.audio)), 1), "seconds": round(len(r.audio) / 48000, 2)}
    rep = listen_file(str(path))
    arr = expand(parse_text(text, path.name))
    info = {
        "name": name, **{k: tune[k] for k in ("title", "by", "shelf", "style", "bars")}, "tempo": tempo, "key": sheet.key,
        "bar": sheet.bar_beats * 60 / tempo, "beat": 60 / tempo, "bars_played": sheet.bars,
        "chars": len(text), "notes": sum(len(e.pitches) for p, evs in arr.parts.items() if p != "drums" for e in evs),
        "rubs": len(score.rubs(text)), "problems": rep.counts()["problem"], "audio": audio,
        "versions": {p.level: {"progression": p.progression, "moments": len(p.moves), "share": round(p.golden_share, 3),
                               "bends": sum(len(m.bends) for m in p.moves),
                               "golden": [[m.start, m.end] for m in p.moves]} for p in plans},
        "took": round(time.perf_counter() - t0, 1)}
    (RENDERS / name / "info.json").write_text(json.dumps(info), encoding="utf-8")
    return info


def page() -> None:
    """songs/golden_reharm/renders/tunes.js: what index.html shows."""
    infos = [json.loads(f.read_text(encoding="utf-8")) for t in tunes() if (f := RENDERS / slug(t["title"]) / "info.json").exists()]
    (RENDERS / "tunes.js").write_text("window.TUNES = " + json.dumps(infos, ensure_ascii=False) + ";\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("leadsheets", nargs="?")
    ap.add_argument("only", nargs="?", default="")
    ap.add_argument("--page", action="store_true", help="rewrite the page's data only")
    ap.add_argument("--jobs", default="auto")
    args = ap.parse_args()
    if not args.page:
        if not args.leadsheets:
            ap.error("give the folder of lead sheets")
        for t in tunes():
            if args.only in slug(t["title"]):
                i = build(t, Path(args.leadsheets), args.jobs if args.jobs == "auto" else int(args.jobs))
                v = i["versions"]
                print(f"{i['name']:42} {i['bars_played']:2} bars {i['audio']['plain']['seconds']:5.0f}s  "
                      + "  ".join(f"{k} {v[k]['moments']:2} ({100 * v[k]['share']:.0f}%)" for k in ("touched", "steeped"))
                      + f"  {i['rubs']} rubs {i['problems']} problems  {[a['lufs'] for a in i['audio'].values()]}  {i['chars']} chars  {i['took']}s", flush=True)
    page()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
