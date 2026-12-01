"""Forty-eight famous chord progressions as short passages, each plain and with golden passing chords.

    .venv/Scripts/python tools/progressions.py                 write, render and describe all of them
    .venv/Scripts/python tools/progressions.py axis --draft    write and check those named "axis", no audio
    .venv/Scripts/python tools/progressions.py --page          the listening page's data only

songs/progressions/tracks.txt holds the music: progression, melody, feel. FEELS below holds the arrangements (who plays,
and what figure). Both versions of a passage share all of it; only the chords, and what follows them, change.

Figures are one bar of characters (`|` starts the next bar), any grid:
    comp and arp:  C/c whole chord (loud/soft)   s short chord   1-4 one voice, lowest first   h/l upper/lower pair   . hold   - rest
    bass:          R root   5 fifth   3 third   8 octave   7 the chord's top note   . hold   - rest
A chord that arrives while a figure holds or rests is struck anyway, so a golden chord is never hidden.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
import time
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "songs" / "progressions"
RENDERS = OUT / "renders"

KITS = {
    "rock": "kick=sampler/black_pearl_kick(gain_db=0,pan=0) snare=sampler/black_pearl_snare(gain_db=0,pan=0) rim=sampler/black_pearl_sidestick(gain_db=0,pan=0) hat=sampler/black_pearl_hat(gain_db=0,pan=.15) ohat=sampler/black_pearl_hat_open(gain_db=-3,pan=.15) ride=sampler/black_pearl_ride(gain_db=0,pan=-.2) cym=sampler/black_pearl_crash(gain_db=-6,pan=-.2) tom=sampler/black_pearl_tom(gain_db=0,pan=.1) floor=sampler/black_pearl_floor_tom(gain_db=0,pan=-.15)",
    "soul": "kick=sampler/red_zeppelin_kick(gain_db=0,pan=0) snare=sampler/red_zeppelin_snare(gain_db=0,pan=0) rim=sampler/red_zeppelin_sidestick(gain_db=0,pan=0) hat=sampler/red_zeppelin_hat(gain_db=0,pan=.15) ohat=sampler/red_zeppelin_hat_open(gain_db=-3,pan=.15) ride=sampler/red_zeppelin_ride(gain_db=0,pan=-.2) cym=sampler/red_zeppelin_crash(gain_db=-6,pan=-.2) tom=sampler/red_zeppelin_tom(gain_db=0,pan=.1)",
    "jazz": "kick=sampler/blonde_bop_kick(gain_db=-4,pan=0) snare=sampler/blonde_bop_snare(gain_db=-3,pan=0) rim=sampler/blonde_bop_sidestick(gain_db=0,pan=0) hat=sampler/blonde_bop_hat_pedal(gain_db=0,pan=.15) ride=sampler/blonde_bop_ride(gain_db=0,pan=-.15)",
    "rods": "kick=sampler/blonde_bop_rods_kick(gain_db=-2,pan=0) snare=sampler/blonde_bop_rods_snare(gain_db=0,pan=0) rim=sampler/blonde_bop_rods_sidestick(gain_db=0,pan=0) hat=sampler/blonde_bop_rods_hat(gain_db=0,pan=.15) ride=sampler/blonde_bop_rods_ride(gain_db=0,pan=-.15)",
    "club": "kick=kick/club_909 snare=snare/bright_909(gain_db=-4) clap=clap/v0(gain_db=-4) hat=hat/fine_closed(gain_db=-8) ohat=hat/soft_open(gain_db=-10)",
    "lofi": "kick=kick/soft_sine snare=snare/dusty(gain_db=-3) rim=snare/dry_rim(gain_db=-5) hat=hat/dark_closed(gain_db=-9) ohat=hat/soft_open(gain_db=-12)",
    "trap": "kick=kick/deep_808 snare=snare/fat_808(gain_db=-3) clap=clap/v0(gain_db=-6) hat=hat/fine_closed(gain_db=-9)",
    "hand": "kick=sampler/busk_cajon_bass(gain_db=0,pan=0) snare=sampler/busk_cajon_left(gain_db=-4,pan=.1) conga=sampler/busk_conga_low_left(gain_db=-2,pan=-.2) high=sampler/busk_conga_high_right(gain_db=-3,pan=.2) shaker=sampler/busk_shaker(gain_db=-6,pan=.25) tamb=sampler/busk_tambourine(gain_db=-8,pan=-.25)",
    "orch": "timp=sampler/timpani(gain_db=0) snare=sampler/studio_snare_2(gain_db=-6,pan=0) cym=sampler/suspended_crash_1(gain_db=-6,pan=0) bd=sampler/bass_drum(gain_db=0,pan=0)",
}
PIANO, UPRIGHT, GRAND = "sampler/grand_piano(release_mul=.15)", "sampler/knight_piano", "sampler/steinway_piano"
RHODES, SUIT, NYLON, STEEL = "sampler/rhodes_stereo", "epiano/warm_suitcase", "sampler/nylon_guitar", "sampler/steel_guitar"
CELLO, VIOLINS = "sampler/cello(attack=.05, release_mul=.15)", "sampler/violins(attack=.05, release_mul=.14)"
FLUTE, SAX, CLAR = "sampler/flute(attack=.03, release_mul=.15)", "sampler/tenor_sax", "sampler/clarinet"
STR_PAD, WARM_PAD = "sampler/violas(attack=.12, release_mul=.2)", "pad/warm"
UPB, FLAT, ROUND, JAZZB = "sampler/upright_bass", "sampler/flatwound_bass", "sampler/roundwound_bass", "sampler/jazz_bass"

# comp, arp: (instrument, first half, second half); None = silent. drums: (kit, first half, second half, fill bar).
FEELS = {
    "anthem": dict(comp=(PIANO, "C...c...c...c...", "C.c.c.c.C.c.c.c."), arp=("sampler/emily_clean", None, "1.3.2.4.3.4.2.3."), pad=STR_PAD,
                   bass=(FLAT, "R.......", "R.RRR.RR"), lead=CELLO, centre=64, crash=True,
                   drums=("rock", dict(kick="X.......x.......", hat="....o.......o..."), dict(kick="X.....x.x.......", snare="....X.......X...", hat="x.o.x.o.x.o.x.o."),
                          dict(kick="X.......X.......", snare="....X...x.x.xxXX", tom="........x.x....."))),
    "ballad": dict(comp=(PIANO, "C.......c.......", "C...c...c...c..."), arp=(NYLON, "1.2.3.4.3.2.3.2.", "1.2.3.4.3.2.3.2."), pad=STR_PAD,
                   bass=(UPB, "R.......", "R...5..."), lead=CELLO, centre=64,
                   drums=("rods", {}, dict(kick="x.......x.......", rim="....x.......x...", hat="o.o.o.o.o.o.o.o."), None)),
    "doowop": dict(comp=(UPRIGHT, "Cccccccccccc", "Cccccccccccc"), pad="organ/soft_chorale", bass=(UPB, "R..5..", "R..5.R"), lead=SAX, centre=64,
                   drums=("rods", dict(hat="x.ox.ox.ox.o", rim="...x.....x.."), dict(kick="x.....x.....", snare="...x.....x..", hat="xooxooxooxoo"), dict(kick="x.....x.....", snare="...x..xxxxXx"))),
    "indie": dict(comp=(STEEL, "C.cs.sCs", "C.cs.sCs"), arp=("sampler/emily_clean", None, "4.3.2.3.4.2.3.1."), pad=WARM_PAD, bass=(ROUND, "R......R", "RRRRRRRR"), lead="sampler/vibraphone", centre=69, crash=True,
                  drums=("rock", dict(kick="x...x...x...x..."), dict(kick="X..x..x.x..x..x.", snare="....X.......X...", hat="x.x.x.x.x.x.x.x."), dict(kick="X.......x.......", snare="....X...x.xxx.XX"))),
    "rock": dict(comp=("organ/rock_rotary", "C.......s.s.C...", "C.......s.s.C..."), arp=("sampler/emily_clean", "s-s-s-s-s-s-s-s-", "C.s-s.C.s-s.C.s-"), bass=(ROUND, "RRRRRRRR", "RRRRRR5R"), lead=SAX, centre=64, crash=True,
                 drums=("rock", dict(kick="X.......X.......", snare="....X.......X...", hat="x.x.x.x.x.x.x.x."), dict(kick="X.x.....X.x.....", snare="....X.......X..o", hat="X.x.X.x.X.x.X.x.", ), dict(kick="X.......X.......", snare="x.x.x.x.xxxxXXXX"))),
    "city": dict(comp=(RHODES, "C..c..s...c.s...", "C..c..s...c.s.c."), arp=("epiano/bell_keys", None, "4.-3-.2.-4-.3.2."), pad=WARM_PAD, bass=(JAZZB, "R..R..8.R..5..8.", "R..R.8R.R.5.8.R."), lead="sampler/saxello", centre=67,
                 drums=("soul", dict(kick="X.......x.......", snare="....X.......X...", hat="x.x.x.x.x.x.x.x."), dict(kick="X..x..x...x..x..", snare="....X..o.o..X...", hat="xoxoxoxoxoxoxoxo"), dict(kick="X..x....x...x...", snare="....X..x..x.xxXX"))),
    "house": dict(comp=("epiano/wide_tremolo", "--C---c---C---c.", "--C---C---C--C--"), arp=("sampler/rhodes_mono", None, "1234234134124123"), pad=WARM_PAD, bass=("bass/round_sub", "--R---R---R---8-", "R.-R-.R.-R-.8.R."), lead="sampler/marimba", centre=69,
                  drums=("club", dict(kick="X...X...X...X...", ohat="..x...x...x...x."), dict(kick="X...X...X...X...", clap="....X.......X...", ohat="..x...x...x...x.", hat="xoxoxoxoxoxoxoxo"), dict(kick="X...X...X.......", clap="....X...x.x.xxxx", hat="xoxoxoxoxoxoxoxo"))),
    "lofi": dict(comp=(SUIT, "C.....c...c.....", "C..c....c.c....."), arp=("sampler/kalimba", None, "--1---3---2---4-"), pad=WARM_PAD, bass=("bass/round_sub", "R.....R...5.....", "R..R....R.5..8.."), lead="sampler/rhodes_vibrato", centre=67, swing=.58, mood="lofi",
                 drums=("lofi", dict(kick="X.........x.....", rim="....x.......x...", hat="o.o.o.o.o.o.o.o."), dict(kick="X..x......x.....", snare="....X.......X...", hat="x.o.x.o.x.o.x.oo"), dict(kick="X..x............", snare="....X.....x.X.x."))),
    "trap": dict(comp=("sampler/fm_piano", "1.2.3.4.3.2.1.2.", "1.2.3.4.3.2.1.2."), arp=(None, None, None), pad="pad/dark", bass=("bass/round_sub", "R.........R.....", "R.....R...R..8.."), lead="sampler/cello_soft", centre=62,
                 drums=("trap", dict(hat="x...x...x...x...", snare="........x......."), dict(kick="X.....x...x.....", snare="........X.......", hat="x.x.xxx.x.x.x.xf"), dict(kick="X.....x.........", snare="........X...x.xx", hat="x.x.x.x.x.xxxxxx"))),
    "soul": dict(comp=(RHODES, "C.....s...c.....", "C..s..C...s.c..."), arp=("sampler/archtop_pickup", "--s---s---s---s-", "----s-------s---"), pad="organ/gospel", bass=(FLAT, "R.....R.5.....8.", "R..R..5.R.8...5."), lead=SAX, centre=64, swing=.55,
                 drums=("soul", dict(kick="X.....x.x.......", rim="....x.......x...", hat="x.o.x.o.x.o.x.o."), dict(kick="X.....xo..x.....", snare="....X..o.o..X..o", hat="X.o.x.o.X.o.x.o."), dict(kick="X.......x.......", snare="....X..x..x.XxXX"))),
    "gospel": dict(comp=(UPRIGHT, "C..c.cC..c.c", "C..C.cC..C.c"), pad="organ/gospel", bass=(FLAT, "R...5.R...8.", "R..R5.R..5.8"), lead="sampler/horn(attack=.05, release_mul=.15)", centre=63,
                   drums=("soul", dict(hat="x.ox.ox.ox.o", rim="...x.....x.."), dict(kick="X.....X..x..", snare="...X.....X..", hat="x.ox.ox.ox.o"), dict(kick="X.....X.....", snare="...X..xxxXXX"))),
    "blues": dict(comp=("sampler/archtop_mic", "C..s.sC..s.s", "C..s.sC..s.s"), arp=(UPRIGHT, None, "...c.....c.."), bass=(UPB, "R3578753", "R3578753"), lead="sampler/archtop_pickup", centre=64, swing=.66, bassgrid=8,
                  drums=("soul", dict(kick="X.....x.....", snare="...x.....x..", hat="x.ox.ox.ox.o"), dict(kick="X....xx.....", snare="...X..o..X..", ride="x.ox.ox.ox.o"), dict(kick="X.....x.....", snare="...X..x.xXxX"))),
    "funk": dict(comp=("sampler/clavisynth", "s--s--s---s-s---", "s--s-ss---s-s-s-"), arp=("sampler/emily_clean", "----s--s----s---", "----s--s----s--s"), pad=None, bass=(JAZZB, "R--R--8-R-5--7-8", "R-R--8-R--5-7-8-"), lead=SAX, centre=64, swing=.54,
                 drums=("soul", dict(kick="X..x......x.....", snare="....X..o.o..X...", hat="x.x.x.x.x.x.x.x."), dict(kick="X.x....x..x..x..", snare="....X..o.o..X..o", hat="XoxoXoxoXoxoXoxo"), dict(kick="X.x.....x.......", snare="....X..xo.xxX.XX"))),
    "reggae": dict(comp=("organ/hollow_jazz", "--s---s---s---s-", "--s-s-s---s-s-s-"), arp=("sampler/emily_clean", "----s-------s---", "----s-------s---"), bass=(FLAT, "R...--R.5.--8...", "R..R--5.--8.5.R."), lead="sampler/clarinet", centre=66, swing=.57,
                   drums=("soul", dict(rim="........x.......", hat="x.o.x.o.x.o.x.o.", kick="........X......."), dict(rim="........X.....x.", hat="x.o.x.o.x.oox.o.", kick="........X......."), dict(kick="........X.......", rim="........X.......", snare="x.xx..x.....x.xx"))),
    "swing": dict(comp=(PIANO, "C--c----|--c--c--", "C--c--c-|--C--c--"), bass=(UPB, "R.3.5.8.", "R.5.3.5."), lead=CLAR, centre=67, swing=.65,
                  drums=("jazz", dict(ride="X.xxX.xx", hat="--x---x-".replace("-", ".")), dict(ride="X.xxX.xx", hat="..x...x.", snare="...o..o.|.......o", kick="o.o.o.o."), dict(ride="X.xxX...", snare="....x.xX", hat="..x....."))),
    "jazzballad": dict(comp=(PIANO, "C.......|c...c...", "C...c..c"), bass=(UPB, "R...5...", "R.3.5.8."), lead="sampler/tenor_sax_vibrato", centre=63, swing=.6,
                       drums=("rods", dict(ride="x.x.x.x."), dict(ride="x.xox.xo", hat="..x...x.", snare="o...o..."), None)),
    "jazzwaltz": dict(comp=(PIANO, "C..c--", "C..c.c"), arp=("sampler/vibraphone", None, "1.2.3."), bass=(UPB, "R.....", "R.3.5."), lead=FLUTE, centre=72, swing=.62,
                      drums=("jazz", dict(ride="x.x.x."), dict(ride="X.x.xx", hat="..x.x.", snare=".....o|...o.."), None)),
    "bossa": dict(comp=(NYLON, "C..c..c...c..c..", "C..c..c...c..c.."), arp=(RHODES, None, "........h.....l."), pad=None, bass=(UPB, "R.....5.5.....R.", "R.....5.5.....R."), lead=FLUTE, centre=71,
                  drums=("rods", dict(rim="x..x..x...x..x..", hat="o.o.o.o.o.o.o.o."), dict(kick="x..xx..xx..xx..x".replace("xx", "x."), rim="x..x..x...x..x..", hat="x.o.x.o.x.o.x.o."), None)),
    "stride": dict(comp=(UPRIGHT, "-c-c", "-C-C"), bass=("sampler/knight_piano", "R-5-", "R-5-"), lead=CLAR, centre=69, swing=.6, arp=("sampler/archtop_mic", "-s-s", "-s-s"),
                   drums=("rods", dict(snare=".o.o", kick="x.x."), dict(snare=".x.x", kick="X.X.", hat="o.o.o.o."), dict(snare="xxxXxxXX", kick="X.......")) ),
    "harpsi": dict(comp=("sampler/english_harpsichord", "4.3.2.3.4.2.1.2.", "1234321412343214"), pad=None, arp=("sampler/violins_soft", "C...c...", "c.c.c.c."), bass=("sampler/cello(attack=.03, release_mul=.1)", "R.R.R.R.", "R.8.R.8."), lead="sampler/oboe", centre=69, drums=None),
    "consort": dict(comp=("sampler/lute_harpsichord", "C..1.23..1.2", "C.12341.2343"), pad="sampler/violas_soft", bass=("sampler/cello_soft", "R.....R.....", "R.....5....."), lead="sampler/flute(attack=.03, release_mul=.15)", centre=70,
                    drums=("hand", {}, dict(tamb="o.....x.....", kick="x.....o....."), None)),
    "strings": dict(comp=(VIOLINS, "C.......c.......", "C...c...c...c..."), arp=("sampler/violas_pizzicato", None, "1.2.3.4.3.2.3.2."), bass=("sampler/double_bass_vibrato", "R.......", "R...8..."), lead="sampler/solo_violin_soft", centre=71, drums=None, range=(50, 68)),
    "hymn": dict(comp=("sampler/pipe_quiet", "C...c...c...c...", "C...c...c...c..."), pad="sampler/violas_soft", bass=("sampler/double_bass_arco", "R.......", "R...R..."), lead="sampler/horn(attack=.06, release_mul=.15)", centre=64, drums=None),
    "flamenco": dict(comp=("sampler/nylon_finger", "C..1234321", "C.cccc.ccc"), arp=("sampler/nylon_pick", None, "4321432143214321"), bass=(UPB, "R.......", "R...5..."), lead="sampler/nylon_guitar", centre=66,
                     drums=("hand", {}, dict(kick="x.....x...x.....", snare="...x....x...x.x.", shaker="o.o.o.o.o.o.o.o."), None)),
    "tango": dict(comp=("sampler/violins_spiccato", "C-c-c-c-", "C-cCc-c-"), arp=(UPRIGHT, "s-s-s-s-", "S-sSs-s-".replace("S", "C")), pad=None, bass=("sampler/double_bass_spiccato", "R-5-R-5-", "R-5-R-58"), lead="sampler/solo_violin", centre=69, drums=None),
    "celtic": dict(comp=(STEEL, "C.cc.cC.cc.c", "C.cc.cC.cc.c"), arp=("sampler/folk_harp", "1.23.41.23.4", "123432123432"), bass=(UPB, "R.....R.....", "R..5..R..5.."), lead=FLUTE, centre=72,
                   drums=("hand", {}, dict(kick="X.....x.....", snare="...o.o...o.o", shaker="ooxooxooxoox"), None)),
    "country": dict(comp=(STEEL, "-.C.-.C.", "-cCc-cCc"), arp=("sampler/archtop_pickup", None, "1.2.3.4."), bass=(UPB, "R...5...", "R...5..."), lead="sampler/solo_violin_soft", centre=69,
                    drums=("rods", dict(kick="x...x...", snare="..o...o."), dict(kick="X...X...", snare="..x...x.", hat="xoxoxoxo"), dict(kick="X...X...", snare="..x.xxXx"))),
    "epic": dict(comp=("sampler/cello_spiccato", "CcccCcccCcccCccc", "CcccCcccCcccCccc"), arp=("sampler/violins_spiccato", None, "1234123412341234"), pad=VIOLINS, bass=("sampler/double_bass_arco", "R.......", "R...R..."), lead="sampler/horn(attack=.05, release_mul=.15)", centre=64, mood="cinematic",
                 drums=("orch", {}, dict(bd="X.......x.......", snare="....o.......o.oo"), None)),
    "time": dict(comp=(PIANO, "C...c...c...c...", "C...c...c...c..."), arp=("sampler/violins_soft", None, "1.3.2.3.4.3.2.3."), pad=STR_PAD, bass=("sampler/cello_soft", "R.......", "R.......",), lead="sampler/horn(attack=.08, release_mul=.2)", centre=62, mood="cinematic",
                 drums=("orch", {}, dict(bd="x.......o......."), None)),
    "wonder": dict(comp=("sampler/folk_harp", "1.2.3.4.3.2.", "123432123432"), pad=VIOLINS, arp=("sampler/glockenspiel", None, "4.....3....."), bass=("sampler/double_bass_vibrato", "R.....", "R..5.."), lead="sampler/flute_expressive", centre=73, mood="cinematic",
                   drums=("orch", {}, dict(bd="x.....o....."), None)),
    "game": dict(comp=("sampler/emily_clean", "s-ss-ss-", "C.ss.sss"), arp=("pluck/dark", "1234123412341234", "1234234134124123"), pad=WARM_PAD, bass=(ROUND, "RRRRRRRR", "R8R8R8R8"), lead="sampler/trumpet_straight_mute", centre=67, crash=True,
                 drums=("rock", dict(kick="X...x...X...x...", snare="....x.......x..."), dict(kick="X.x.X.x.X.x.X.x.", snare="....X.......X...", hat="x.x.x.x.x.x.x.x."), dict(kick="X...X...X...X...", snare="x.xxx.xxxxxxXXXX"))),
}
TARGET = {"lead": -19.0, "comp": -20.5, "arp": -25.0, "pad": -28.0, "bass": -22.0, "drums": -25.0}


# --------------------------------------------------------------------------------------------------- tracks.txt
def tracks() -> list[dict]:
    """Each block: `@id | numerals | name | shelf | feel | tempo meter | transpose`, then `key: value` lines."""
    out = []
    for block in re.split(r"\n(?=@)", "\n" + (OUT / "tracks.txt").read_text(encoding="utf-8")):
        lines = [x for x in block.strip().splitlines() if x.strip() and not x.startswith("#")]
        if not lines or not lines[0].startswith("@"):
            continue
        f = [x.strip() for x in lines[0][1:].split("|")]
        tempo, meter = f[5].split()
        t = dict(name=f[0], numerals=f[1], title=f[2], shelf=f[3], feel=f[4], tempo=float(tempo),
                 meter=tuple(int(x) for x in meter.split("/")), shift=int(f[6]), over={}, phrases={})
        for line in lines[1:]:
            k, _, v = line.partition(":")
            k, v = k.strip(), v.strip()
            if k in ("why", "chords", "end", "tune", "last", "minor", "bend"):
                t[k] = v
            elif k == "set":                                 # one override of the feel per line: set: lead=sampler/...
                a, _, b = v.partition("=")
                t["over"][a.strip()] = b.strip()
            else:
                t["phrases"][k] = v
        t["number"] = len(out) + 1
        out.append(t)
    return out


def sheet_of(t: dict):
    """The passage as a lead sheet (in C or A minor, then moved to its key) and the bar its second half starts on."""
    from songmap.parse.notes import parse_motif
    from songmap.reharm.leadsheet import LeadSheet, Tone
    from songmap.theory.harmony import parse_progression
    bb = t["meter"][0] * 4 / t["meter"][1]
    order = t["tune"].split()
    melody, at, half = [], 0.0, None
    for i, name in enumerate(order):
        text = t["phrases"][name]
        evs = parse_motif(text, octave=4, beats_per_bar=bb, name=f"{t['name']} phrase {name}")
        if abs(evs.length / bb - round(evs.length / bb)) > 1e-6:
            raise ValueError(f"{t['name']}: phrase {name} lasts {evs.length / bb:.3f} bars")
        if i == (len(order) + 1) // 2:
            half = round(at / bb)
        for e in evs:
            if e.pitches:
                melody.append(Tone(at + e.beat, e.dur, float(e.pitches[0])))
        at += evs.length
    chords, beat, prog = [], 0.0, parse_progression(t["chords"], bb, 1)
    for c, d in itertools.cycle(prog):
        if beat >= at - 1e-6:
            break
        chords.append((beat, c.symbol if c else "N.C."))
        beat += d
    if abs(beat - at) > 1e-6:
        raise ValueError(f"{t['name']}: the chords end at bar {beat / bb:.2f}, the melody at {at / bb:.2f}")
    chords.append((at, t["end"]))
    last = parse_motif(t.get("last", "c1"), octave=4, beats_per_bar=bb)
    melody += [Tone(at + e.beat, min(e.dur, bb - e.beat), float(e.pitches[0])) for e in last if e.pitches]
    sheet = LeadSheet(t["title"], t["meter"], "Am" if t.get("minor") else "C", round(at / bb) + 1, melody, chords, t["tempo"])
    return sheet.transpose(t["shift"]), half


# --------------------------------------------------------------------------------------------------- voices
@lru_cache(maxsize=8192)
def _voicings(sym: str, lo: int, hi: int) -> list[tuple[float, ...]]:
    from songmap.theory.harmony import Chord
    c = Chord.parse(sym)
    ivs = sorted(set(round(i * 3) for i in c.intervals))
    need = [i for i in ivs if i != 21 and not (len(ivs) > 4 and i == 0)] if len(ivs) > 4 else ivs     # ninths drop root, fifth
    need = need[:4]
    pcs = [round(c.root * 3 + i) % 36 for i in need]
    pool = [p for p in range(lo * 3, hi * 3 + 1) if p % 36 in pcs]
    out = []
    for v in itertools.combinations(pool, 4):
        if len({p % 36 for p in v}) == len(set(pcs)) and v[3] - v[0] <= 48 and all(b - a >= 3 for a, b in zip(v, v[1:])):
            out.append(tuple(p / 3 for p in v))
    return out


def reach(use: str, lo: int, hi: int) -> tuple[int, int]:
    """(lo, hi), moved up or down to fit the instrument's recorded range."""
    from songmap.instruments.sampler.library import manifest
    v = manifest()["voices"].get(use.partition("/")[2].partition("(")[0]) if use.startswith("sampler/") else None
    if v:
        a, b = v["range"]
        up = max(0, a - lo)
        lo, hi = lo + up, hi + up
        down = max(0, hi - b)
        lo, hi = max(a, lo - down), hi - down
    return lo, hi


def voiced(progression, lo=52, hi=70):
    """[(start, dur, symbol, four pitches)]: each chord as close as possible to the one before it."""
    out, at, prev = [], 0.0, None
    for sym, d in progression:
        if sym != "N.C.":
            mid = (lo + hi) / 2
            v = min(_voicings(sym, lo, hi), key=lambda v: (sum(abs(a - b) for a, b in zip(v, prev)) if prev else 0)
                    + .25 * abs(sum(v) / 4 - mid) + (.6 if v[1] - v[0] < 2 else 0))
            out.append((at, d, sym, v))
            prev = v
        at += d
    return out


def _slots(fig: str, t0: float, t1: float, bb: float):
    """(beat, beats until the next mark, character) for a figure repeated over t0..t1 (bars counted from t0)."""
    bars = fig.split("|")
    marks, n = [], round((t1 - t0) / bb)
    for b in range(n):
        bar = bars[b % len(bars)]
        for i, ch in enumerate(bar):
            marks.append((t0 + b * bb + i * bb / len(bar), ch))
    out = []
    for i, (at, ch) in enumerate(marks):
        if ch == ".":
            continue
        j = next((k for k in range(i + 1, len(marks)) if marks[k][1] != "."), None)
        out.append((at, (marks[j][0] if j is not None else t1) - at, ch))
    return out


def comp_part(segs, figs, spans, bb, *, octave=0):
    from songmap.parse.clip import ClipNote
    out = []
    for fig, (t0, t1) in zip(figs, spans):
        if not fig:
            continue
        marks = _slots(fig, t0, t1, bb)
        broken = all(ch in "1234hl-." for ch in fig.replace("|", ""))
        for a, d, _, v in segs:
            b = a + d
            if b <= t0 + 1e-6 or a >= t1 - 1e-6:
                continue
            mine = [(at, min(dur, b - at), ch) for at, dur, ch in marks if a - 1e-6 <= at < b - 1e-6 and ch != "-"]
            first = mine[0][0] if mine else b
            if first > a + min(d / 2, 1) - 1e-6 and not (broken and first < a + d / 2):     # an arrival nothing would strike
                mine.insert(0, (a, min(first, b) - a, "c"))
            elif first > a + 1e-6 and any(at < a < at + dur - 1e-6 and ch != "-" for at, dur, ch in marks) and not broken:
                mine.insert(0, (a, first - a, "c"))                                          # a held chord moves with the harmony
            for at, dur, ch in mine:
                p = {"h": v[2:], "l": v[:2]}.get(ch) or ((v[int(ch) - 1],) if ch in "1234" else v)
                vel = {"C": .66, "c": .54, "s": .56}.get(ch, .56) + (.05 if abs((at - t0) % bb) < 1e-6 else 0)
                length = min(dur, .3) if ch == "s" else dur * (.96 if ch in "Cc" else 1)
                vel += .03 * ((round(at * 2) % 4 == 0) - (round(at * 4) % 8 == 6))                 # nothing strikes twice alike
                if broken:                                                                   # arpeggios ring a little
                    length = min(max(dur, 1.0), b - at)
                out.append(ClipNote(beat=_g(at), dur=max(_g(length), 1 / 6), pitches=tuple(x + 12 * octave for x in p), vel=round(vel, 3)))
    return sorted(out, key=lambda n: n.beat)


def bass_part(segs, figs, spans, bb, chord_of, floor=28):
    from songmap.parse.clip import ClipNote
    out, prev = [], 38.0
    for fig, (t0, t1) in zip(figs, spans):
        if not fig:
            continue
        marks = _slots(fig, t0, t1, bb)
        for a, d, sym, _ in segs:
            b = a + d
            if b <= t0 + 1e-6 or a >= t1 - 1e-6:
                continue
            c = chord_of(sym)
            low = min((c.bass + 12 * k for k in range(1, 6) if floor <= c.bass + 12 * k <= max(45, floor + 12)), key=lambda p: abs(p - prev) + .4 * abs(p - 36))
            prev = low
            tone = lambda i: low + (c.root + c.intervals[min(i, len(c.intervals) - 1)] - c.bass) % 12
            mine = [(at, min(dur, b - at), ch) for at, dur, ch in marks if a - 1e-6 <= at < b - 1e-6 and ch != "-"]
            if not mine or mine[0][0] > a + 1e-6 and (mine[0][0] > a + .5 + 1e-6 or any(at < a < at + dur - 1e-6 and ch != "-" for at, dur, ch in marks)):
                mine.insert(0, (a, (mine[0][0] if mine else b) - a, "R"))
            mine[0] = (mine[0][0], mine[0][1], "R")                                           # the root first, always
            for at, dur, ch in mine:
                p = {"R": low, "3": tone(1), "5": tone(2), "7": tone(3), "8": low + 12}[ch]
                out.append(ClipNote(beat=_g(at), dur=max(_g(dur * .94), 1 / 6), pitches=(p,), vel=.64 if abs((at - t0) % bb) < 1e-6 else .58 if abs(at % 2) < 1e-6 else .54))
    return out


def _g(x: float) -> float:
    return round(x * 12) / 12


def _split(notes, spans):
    from dataclasses import replace
    return [[replace(n, beat=n.beat - a, dur=min(n.dur, b - n.beat)) for n in notes if a - 1e-6 <= n.beat < b - 1e-6] for a, b in spans]


def _lanes(feel, which: int, bars: int, fill: bool) -> str:
    kit, first, second, last = feel["drums"]
    pat = (first, second)[which]
    if not pat and not (fill and last):
        return ""
    lanes = {}
    for lane in {**pat, **((last or {}) if fill else {})}:
        bar = pat.get(lane, "................")
        cycle = bar.split("|")
        row = [cycle[i % len(cycle)] for i in range(bars)]
        if fill and last:
            row[-1] = last.get(lane, "." * len(cycle[0]))
        lanes[lane] = row
    if which == 1 and feel.get("crash"):
        lanes["cym"] = ["X" + "." * 15] + ["." * 16] * (bars - 1)
    return "{" + ", ".join(f'{k}: "{" | ".join(v)}"' for k, v in lanes.items() if any(c not in ".-" for x in v for c in x)) + "}"


# --------------------------------------------------------------------------------------------------- the score
VERSIONS = ("plain", "golden")


def feel_of(t: dict) -> dict:
    import ast
    f = dict(FEELS[t["feel"]])
    for k, v in t["over"].items():
        if k in ("comp", "arp", "bass"):                     # set: comp = figure A / figure B   (or instrument first: inst / A / B)
            if v == "none":
                f[k] = None
                continue
            xs = [x.strip() or None for x in v.split("/ ")]
            old = f.get(k) or (None, None, None)
            f[k] = (old[0], *xs) if len(xs) == 2 else tuple(xs)
        elif k in ("centre", "swing", "range"):
            f[k] = ast.literal_eval(v)
        else:
            f[k] = None if v == "none" else v
    return f


def thin(plan, most: float = .3):
    """The progression stays in front: in every four bars the weakest golden moments go until the rest take `most` of the time."""
    from songmap.reharm.golden import _build
    span, keep = 4 * plan.sheet.bar_beats, []
    for k in range(int(plan.sheet.beats // span) + 1):
        here = sorted((m for m in plan.moves if int((m.end - 1e-6) // span) == k), key=lambda m: -m.score)
        used = 0.0
        for m in here:
            if used + m.each * len(m.chords) <= most * span + 1e-6:
                keep.append(m)
                used += m.each * len(m.chords)
    return _build(plan.sheet, plan.level, sorted(keep, key=lambda m: m.end))


def compose(t: dict, versions=VERSIONS) -> tuple[str, dict]:
    """(score text, {version: plan})."""
    from songmap.parse.clip import ClipNote, write_notes
    from songmap.reharm.golden import reharmonize
    from songmap.theory.harmony import Chord
    feel, (sheet, half) = feel_of(t), sheet_of(t)
    bb, n = sheet.bar_beats, sheet.bars - 1
    spans = [(0.0, half * bb), (half * bb, n * bb), (n * bb, (n + 1) * bb)]
    total = sum(x.dur for x in sheet.melody)
    mean = sum(x.pitch * x.dur for x in sheet.melody) / total
    up = 12 * round((feel["centre"] - mean) / 12)
    lows, highs = min(x.pitch for x in sheet.melody), max(x.pitch for x in sheet.melody)
    a, b = reach(feel["lead"], 0, 127)
    up += 12 if lows + up < a else -12 if highs + up > b else 0
    floor = reach(feel["bass"][0], 28, 45)[0]
    insts = {"lead": feel["lead"], "comp": feel["comp"][0], "bass": feel["bass"][0]}
    if feel.get("arp") and feel["arp"][0]:
        insts["arp"] = feel["arp"][0]
    if feel.get("pad"):
        insts["pad"] = feel["pad"]
    head = [f"# {t['title']} ({t['numerals']}): a passage on one progression, plain and then with golden passing chords.",
            f"# {t.get('why', '')}", "# Made by tools/progressions.py from songs/progressions/tracks.txt; edit it there or here."]
    body, plans = [], {}
    for ver in versions:
        plan = plans[ver] = reharmonize(sheet, "plain" if ver == "plain" else "steeped", tempo=t["tempo"], bend=bool(t.get("bend")))
        if ver != "plain":
            plan = plans[ver] = thin(plan)
        for m in plan.moves:
            head.append(f"#   bar {m.start / bb + 1:5.2f}  {m.kind:9} {' - '.join(m.chords)}")
        lo, hi = feel.get("range", (52, 70))
        segs = voiced(plan.progression, *reach(feel["comp"][0], lo, hi))
        full = lambda x: (x[1], x[2], "C" + "." * 7)
        parts = {"comp": comp_part(segs, full(feel["comp"]), spans, bb),
                 "bass": bass_part(segs, (feel["bass"][1], feel["bass"][2], "R" + "." * 7), spans, bb, Chord.parse, floor)}
        if "arp" in insts:
            a = (64, 82) if mean + up < 67 else (55, 72)                      # out of the melody's way
            parts["arp"] = comp_part(voiced(plan.progression, *reach(insts["arp"], *a)), (feel["arp"][1], feel["arp"][2], None), spans, bb)
        if "pad" in insts:
            a = (62, 79) if mean + up < 66 else (52, 69)
            parts["pad"] = comp_part(voiced(plan.progression, *reach(insts["pad"], *a)), (None, "C" + "." * 15, "C" + "." * 15), spans, bb)
        ps = [x.pitch for x in plan.melody]
        top, bottom = max(ps), min(ps)
        parts["lead"] = [ClipNote(beat=x.beat, dur=x.dur, pitches=(x.pitch + up,),
                                  vel=round(.5 + .1 * (x.pitch - bottom) / max(top - bottom, 1) + (.05 if abs(x.beat % bb) < 1e-6 else 0), 3)) for x in plan.melody]
        for i, sec in enumerate(("first", "second", "end")):
            bars = round((spans[i][1] - spans[i][0]) / bb)
            line = []
            for part in ("lead", "comp", "arp", "pad", "bass"):
                notes = _split(parts.get(part, []), spans)[i]
                if notes:
                    body.append(f'{ver}_{sec}_{part} = {{notes: "{write_notes(notes, bars=bars, beats_per_bar=bb)}"}}')
                    line.append(f"{part}:{ver}_{sec}_{part}")
            if feel.get("drums") and i < 2:
                d = _lanes(feel, i, bars, i == 0 or feel["drums"][3] is not None)
                if d:
                    line.append("drums:" + d)
            if feel.get("drums") and i == 2 and feel["drums"][0] in ("rock", "soul", "jazz", "club", "lofi", "trap"):
                line.append('drums:{kick: "X..............."}')
            prog = []
            at = 0.0
            for sym, d in plan.progression:
                a, b = max(at, spans[i][0]), min(at + d, spans[i][1])
                if b > a + 1e-6:
                    prog.append(f"{sym}:{(b - a) / bb:.8f}".rstrip("0").rstrip("."))
                at += d
            dyn = ("mp<mf", "mf", "mf>mp")[i]
            body.append(f'{ver}_{sec} {bars} | {" ".join(line)} chords="{" ".join(prog)}" dyn={dyn}' + (f" swing={feel['swing']}" if feel.get("swing") else ""))
    key = sheet.key
    head.append(f'song "{t["title"]}" {t["tempo"]:g} {t["meter"][0]}/{t["meter"][1]} {key} fps=30 seed={t["number"]} tail=3 mood={feel.get("mood", "balanced")} tuning=36edo')
    head.append("inst " + " ".join(f"{k}={v}" for k, v in insts.items()))
    if feel.get("drums"):
        head.append("kit " + KITS[feel["drums"][0]])
    halls = {"lead": .2, "comp": .14, "arp": .22, "pad": .26, "bass": .03}
    mix = [f"{p} 0 hall={halls[p]}" for p in insts] + (["drums 0 hall=.05"] if feel.get("drums") else [])
    tail = ["mix " + " | ".join(mix), "master standard lufs=-18 glue=none"]
    # definitions first, then the form
    defs = [x for x in body if " = {notes" in x]
    form = [x for x in body if " = {notes" not in x]
    return "\n".join(head + defs + form + tail) + "\n", plans


def build(t: dict, draft: bool, jobs) -> dict:
    from songmap.export import qa
    from songmap.export.wav import write_mp3, write_wav24
    from songmap.gui.project import parse_text
    from songmap.listen import listen_file
    from songmap.reharm import score
    from songmap.render import RenderCache, render
    t0 = time.perf_counter()
    name = f"{t['number']:02d}_{t['name']}"
    text, plans = compose(t)
    if not draft:
        text = score.balance(text, workers=jobs, target=TARGET)
    path = OUT / f"{name}.sm"
    path.write_text(text, encoding="utf-8", newline="\n")
    rep = listen_file(str(path))
    sheet, half = sheet_of(t)
    feel = feel_of(t)
    info = {"name": name, **{k: t.get(k, "") for k in ("numerals", "title", "shelf", "feel", "why", "chords")}, "tempo": t["tempo"], "key": sheet.key,
            "meter": f"{t['meter'][0]}/{t['meter'][1]}", "beat": 60 / t["tempo"], "bar": sheet.bar_beats * 60 / t["tempo"], "bars": sheet.bars,
            "lead": feel["lead"].split("(")[0].split("/")[-1].replace("_", " "), "comp": feel["comp"][0].split("(")[0].split("/")[-1].replace("_", " "),
            "rubs": len(score.rubs(text)), "problems": rep.counts()["problem"], "chars": len(text),
            "versions": {v: {"progression": p.progression, "moments": len(p.moves), "share": round(p.golden_share, 3), "bends": sum(len(m.bends) for m in p.moves), "kinds": [m.kind for m in p.moves],
                             "golden": [[m.start, m.end] for m in p.moves]} for v, p in plans.items()}}
    info["findings"] = [f for f in rep.text().splitlines() if f.strip().startswith("problem")]
    if not draft:
        mix = next(x for x in text.splitlines() if x.startswith("mix "))
        cache, done, info["audio"] = RenderCache(), {}, {}
        (RENDERS / name).mkdir(parents=True, exist_ok=True)
        for v in VERSIONS:
            one, _ = compose(t, (v,))
            one = "\n".join(mix if x.startswith("mix ") else x for x in one.splitlines()) + "\n"
            done[v] = render(parse_text(one, f"{name}.sm"), note_cache=cache, workers=jobs)
        quietest = min(qa.lufs(r.audio) for r in done.values())          # an A/B must not be decided by loudness
        for v, r in done.items():
            r.audio = r.audio * 10 ** ((quietest - qa.lufs(r.audio)) / 20)
            wav = RENDERS / name / f"{v}.wav"
            write_wav24(str(wav), r.audio)
            write_mp3(str(wav.with_suffix(".mp3")), str(wav))
            wav.unlink()
            info["audio"][v] = {"lufs": round(float(qa.lufs(r.audio)), 1), "seconds": round(len(r.audio) / 48000, 2),
                                "stems": {k: round(float(qa.lufs(s)), 1) for k, s in r.stems.items() if k in TARGET}}
        (RENDERS / name / "info.json").write_text(json.dumps(info), encoding="utf-8")
    info["took"] = round(time.perf_counter() - t0, 1)
    return info


def page() -> None:
    infos = [json.loads(f.read_text(encoding="utf-8")) for t in tracks()
             if (f := RENDERS / f"{t['number']:02d}_{t['name']}" / "info.json").exists()]
    (RENDERS / "tunes.js").write_text("window.TUNES = " + json.dumps(infos, ensure_ascii=False) + ";\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*", help="names (or parts of names) to build")
    ap.add_argument("--draft", action="store_true", help="write and check the scores without rendering")
    ap.add_argument("--page", action="store_true")
    ap.add_argument("--jobs", default="auto")
    args = ap.parse_args()
    bad = 0
    if not args.page:
        for t in tracks():
            if args.only and not any(o in t["name"] for o in args.only):
                continue
            try:
                i = build(t, args.draft, args.jobs if args.jobs == "auto" else int(args.jobs))
            except Exception as e:                                    # noqa: BLE001  (report it and go on with the others)
                bad += 1
                print(f"!! {t['number']:02d}_{t['name']}: {type(e).__name__}: {e}", flush=True)
                continue
            g = i["versions"]["golden"]
            print(f"{i['name']:26} {i['bars']:2} bars {i['bars'] * i['bar']:4.0f}s  gold {g['moments']:2} ({100 * g['share']:2.0f}%) {','.join(sorted(set(g['kinds'])))}"
                  f"  rubs {i['rubs']} problems {i['problems']}  {[a['lufs'] for a in i['audio'].values()] if 'audio' in i else ''} {i['took']}s", flush=True)
            for f in i["findings"]:
                print("      " + f[:170])
    if not args.draft:
        page()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
