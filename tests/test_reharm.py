"""Golden reharmonization: reading lead sheets, where golden chords may go, and the score it writes."""
import io
import zipfile

import pytest

from songmap.arrange.expand import expand
from songmap.gui.project import parse_text
from songmap.parse.errors import SongError
from songmap.reharm import golden, leadsheet, score
from songmap.reharm.leadsheet import LeadSheet, Tone
from songmap.theory.harmony import parse_chord


def xml(measures, fifths=0, mode="major", beats=4, divisions=2):
    head = (f"<attributes><divisions>{divisions}</divisions><key><fifths>{fifths}</fifths><mode>{mode}</mode></key>"
            f"<time><beats>{beats}</beats><beat-type>4</beat-type></time></attributes>")
    body = "".join(f"<measure number='{i}'>{head if i == 0 else ''}{m}</measure>" for i, m in enumerate(measures))
    return (f"<?xml version='1.0'?><!DOCTYPE score-partwise PUBLIC 'x' 'y'><score-partwise><work><work-title>Tune</work-title></work>"
            f"<part id='P1'>{body}</part></score-partwise>").encode()


def n(step, octave, dur, alter=0, tie=""):
    t = "".join(f"<tie type='{x}'/>" for x in tie.split())
    return f"<note><pitch><step>{step}</step><alter>{alter}</alter><octave>{octave}</octave></pitch><duration>{dur}</duration>{t}</note>"


def rest(dur):
    return f"<note><rest/><duration>{dur}</duration></note>"


def h(root, kind="major", alter=0, bass=None):
    b = f"<bass><bass-step>{bass}</bass-step></bass>" if bass else ""
    return f"<harmony><root><root-step>{root}</root-step><root-alter>{alter}</root-alter></root><kind>{kind}</kind>{b}</harmony>"


TWINKLE = LeadSheet("Twinkle", (4, 4), "C", 4, [Tone(*t) for t in (
    (0, 1, 60), (1, 1, 60), (2, 1, 67), (3, 1, 67), (4, 1, 69), (5, 1, 69), (6, 2, 67),
    (8, 1, 65), (9, 1, 65), (10, 1, 64), (11, 1, 64), (12, 1, 62), (13, 1, 62), (14, 2, 60))],
    [(0, "C"), (4, "F"), (6, "C"), (8, "F"), (10, "C"), (12, "G7"), (14, "C")])


# ------------------------------------------------------------------------------------------------ lead sheets
def test_musicxml_melody_chords_ties_and_pickup():
    s = leadsheet.loads(xml([n("G", 4, 2), h("C") + n("E", 5, 8, tie="start"), n("E", 5, 4, tie="stop") + h("G", "dominant", bass="B") + n("D", 5, 4)]))
    assert (s.title, s.key, s.meter, s.bars, s.pickup) == ("Tune", "C", (4, 4), 3, 3)
    assert s.melody == [Tone(3, 1, 67), Tone(4, 6, 76), Tone(10, 2, 74)]
    assert s.chords == [(4, "C"), (10, "G7/B")]
    assert s.spans() == [(0, 4, "N.C."), (4, 10, "C"), (10, 12, "G7/B")]


def test_compressed_scores_and_flat_keys():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("META-INF/container.xml", "<x/>")
        z.writestr("score.xml", xml([h("B", "major-seventh", -1) + n("D", 5, 8)], fifths=-2))
    s = leadsheet.loads(buf.getvalue())
    assert s.key == "Bb" and s.chords == [(0, "Bbmaj7")]


def test_a_bar_of_the_wrong_length_does_not_shift_the_rest():
    s = leadsheet.loads(xml([h("C") + n("C", 4, 8), n("D", 4, 8) + n("E", 4, 4), h("F") + n("F", 4, 8)]))
    assert [t.beat for t in s.melody] == [0, 4, 8] and s.chords[-1] == (8, "F")


def test_every_chord_kind_is_one_the_engine_plays():
    for q in set(leadsheet.KINDS.values()):
        parse_chord("Eb" + q)


@pytest.mark.parametrize("data, says", [
    (b"not xml", "MusicXML"), (b"<!DOCTYPE a [<!ENTITY x 'y'>]><score-partwise/>", "entities"),
    (b"<score-timewise/>", "partwise"), (xml([n("C", 4, 8)]), "chord symbols"), (b"PK\x03\x04junk", "")])
def test_bad_files_are_refused(data, says):
    with pytest.raises(SongError, match=says):
        leadsheet.loads(data)


def test_clip_and_transpose():
    s = TWINKLE.clip(2, 3)
    assert s.bars == 2 and s.chords[0] == (0.0, "F") and s.melody[0] == Tone(0, 1, 69)
    t = TWINKLE.transpose(3)
    assert t.key == "Eb" and t.chords[5] == (12, "Bb7") and t.melody[0].pitch == 63
    with pytest.raises(SongError):
        TWINKLE.clip(3, 9)


def test_transposed_chords_are_spelled_in_the_new_key():
    minor = LeadSheet("x", (4, 4), "Am", 1, [Tone(0, 4, 60)], [(0, "Am"), (1, "F"), (2, "E")])
    assert minor.transpose(-2).chords == [(0, "Gm"), (1, "Eb"), (2, "D")] and minor.transpose(-2).key == "Gm"
    major = LeadSheet("x", (4, 4), "C", 1, [Tone(0, 4, 60)], [(0, "Ab"), (1, "Em"), (2, "C")])
    assert major.transpose(4).chords == [(0, "C"), (1, "G#m"), (2, "E")] and major.transpose(2).chords[0] == (0, "Bb")


def test_cut_plays_ranges_one_after_another_and_can_settle_the_ending():
    s = TWINKLE.cut("1-2, 4-4")
    assert s.bars == 3 and s.spans()[-2:] == [(8, 10, "G7"), (10, 12, "C")] and s.melody[-1] == Tone(10, 2, 60)
    assert TWINKLE.cut("1-4,1-4").bars == 8
    assert TWINKLE.cut("1-4", end="C").chords[-1] == (12.0, "C")
    for bad in ("four", "1-2,", "3-9", ""):
        with pytest.raises(SongError):
            TWINKLE.cut(bad)


# ------------------------------------------------------------------------------------------------ golden choices
def test_plain_is_the_tune_as_written():
    p = golden.reharmonize(TWINKLE, "plain")
    assert not p.moves and p.melody == TWINKLE.melody
    assert p.progression == [(s, b - a) for a, b, s in TWINKLE.spans()]


@pytest.mark.parametrize("level", ["touched", "steeped"])
def test_versions_keep_the_tunes_length_and_never_rub(level):
    p = golden.reharmonize(TWINKLE, level, tempo=80)
    assert p.moves and sum(d for _, d in p.progression) == pytest.approx(TWINKLE.beats)
    for m in p.moves:
        for k, sym in enumerate(m.chords):
            t0, t1 = m.start + k * m.each, m.start + (k + 1) * m.each
            for t in p.melody:
                if min(t.end, t1) - max(t.beat, t0) > golden.GRAZE:
                    assert min(golden.apart(golden.pc(t.pitch), c) for c in golden.steps_of(sym)) not in (1, 2)


def test_the_tune_ends_on_its_own_last_chord():
    for level in golden.LEVELS:
        assert golden.reharmonize(TWINKLE, level, tempo=60).progression[-1][0] == "C"


def test_touched_never_changes_the_melody_and_uses_less_gold():
    touched, steeped = (golden.reharmonize(TWINKLE, lv, tempo=80) for lv in ("touched", "steeped"))
    assert touched.melody == TWINKLE.melody
    assert touched.golden_share <= steeped.golden_share


def test_a_held_note_that_rubs_blocks_the_chord():
    def sheet(pitch):
        return LeadSheet("x", (4, 4), "C", 2, [Tone(0, 8, pitch)], [(0, "G"), (4, "C")])
    assert golden.judge(sheet(67), "vCg/G", 3, 4, False)[0] > .5        # G is in vCg/G: a common tone
    assert golden.judge(sheet(64), "vCg/G", 3, 4, False) is None        # E is two sixth-steps from its ^Eb
    assert golden.judge(sheet(64), "vCg/G", 3, 4, True) is None         # ... and, held past the chord, can't bend


def test_a_short_note_bends_onto_the_chord_when_allowed():
    s = LeadSheet("x", (4, 4), "C", 2, [Tone(0, 3, 67), Tone(3, 1, 64), Tone(4, 4, 60)], [(0, "G"), (4, "C")])
    score_, bends, _ = golden.judge(s, "vCg/G", 3, 4, True)
    assert list(bends) == [1] and golden.pc(bends[1]) in golden.steps_of("vCg/G")


def test_projection_keeps_one_note_and_bends_two():
    for sym, want in (("C", "Cg"), ("Am", "vAg"), ("Fmaj7", "Fg7"), ("G7", "Gg")):
        assert golden.projection(sym) == want
        a, b = golden.steps_of(golden.simple(sym)), golden.steps_of(want.replace("g7", "g"))
        assert len(a & b) == 1
    assert golden.projection("Bdim") is None


def test_chords_whose_bass_rubs_themselves_take_their_root():
    for x, y in (("F", "C"), ("Bb", "F"), ("C", "G"), ("G", "C")):
        for _, syms, _ in golden._between(x, y):
            for s in syms:
                cs = sorted(golden.steps_of(s))
                assert all(golden.apart(a, b) not in (1, 2) for a in cs for b in cs if a != b), s


# ------------------------------------------------------------------------------------------------ the score
@pytest.mark.parametrize("style", sorted(score.STYLES))
def test_every_style_writes_a_valid_score_without_rubs(style):
    text, plans = score.write(TWINKLE, style, sampled=False)
    arr = expand(parse_text(text, "x.sm"))
    assert [s.name for s in arr.timeline.sections] == ["plain", "touched", "steeped"]
    assert all(s.bars == 4 for s in arr.timeline.sections) and not arr.warnings
    assert score.rubs(text) == []
    assert len([e for e in arr.parts["melody"] if e.section == "plain"]) == len(TWINKLE.melody)


def test_three_four_and_six_eight():
    for meter, bars in (((3, 4), 4), ((6, 8), 4)):
        bb = meter[0] * 4 / meter[1]
        s = LeadSheet("w", meter, "G", bars, [Tone(i * bb, bb, 67 + i) for i in range(bars)],
                      [(0, "G"), (bb, "C"), (2 * bb, "D7"), (3 * bb, "G")])
        text, _ = score.write(s, "waltz", sampled=False)
        assert expand(parse_text(text, "x.sm")).timeline.sections[0].bars == bars


def test_balance_brings_the_stems_to_their_places():
    from songmap.export.qa import lufs
    from songmap.render import render
    text, _ = score.write(TWINKLE, "ballad", sampled=False, levels=("touched",))
    r = render(parse_text(score.balance(text), "x.sm"))
    for part in ("melody", "chords", "bass"):
        assert lufs(r.stems[part]) == pytest.approx(score.TARGET[part], abs=1.0)


def test_the_command(tmp_path, capsys):
    from songmap.cli import main
    f = tmp_path / "tune.musicxml"
    f.write_bytes(xml([h("C") + n("E", 5, 4) + n("G", 5, 4), h("F") + n("A", 5, 8), h("G", "dominant") + n("G", 5, 8), h("C") + n("C", 5, 8)]))
    out = tmp_path / "out.sm"
    args = ["reharm", str(f), "-o", str(out), "--no-balance", "--style", "ballad", "--bars", "1-4"]
    assert main(args) == 0 and "0 rubs" in capsys.readouterr().out
    assert expand(parse_text(out.read_text(encoding="utf-8"), "x.sm")).timeline.total_bars == 12
    assert main(args) == 2                                             # it doesn't overwrite
    assert main([*args, "--force"]) == 0
    assert main([*args[:-1], "four"]) == 1                              # a song error, said plainly


def test_chord_times_do_not_drift():
    """Thirds of a 3/4 bar, rounded one by one, add up to a chord change just after the barline."""
    from types import SimpleNamespace as N

    from songmap.reharm.score import _prog
    plan = N(sheet=N(bar_beats=3.0), progression=[("Am", 2), ("Ag", .5), ("vDg/A", .5), ("D7", 2), ("vGg/D", 1)] * 16)
    ends, at = [], 0.0
    for x in _prog(plan).split():
        at += float(x.rpartition(":")[2])
        ends.append(at)
    beats = 0.0
    for e, (_, d) in zip(ends, plan.progression):
        beats += d
        assert abs(e - beats / 3) < 1e-8
