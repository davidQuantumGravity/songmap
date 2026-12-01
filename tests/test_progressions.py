"""The forty-eight progressions (tools/progressions.py): the text file, the figures, and the scores."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import progressions as P  # noqa: E402

from songmap.arrange.expand import expand  # noqa: E402
from songmap.gui.project import parse_text  # noqa: E402
from songmap.reharm import score  # noqa: E402

TRACKS = P.tracks()
CHECKED = TRACKS[:2] if os.environ.get("CI") else TRACKS      # golden paths take seconds per chord pair until they are cached


def test_there_are_forty_eight_with_names_of_their_own():
    assert len(TRACKS) == 48 and len({t["name"] for t in TRACKS}) == 48
    assert all(t["feel"] in P.FEELS and t["why"] for t in TRACKS)


@pytest.mark.parametrize("t", CHECKED, ids=lambda t: t["name"])
def test_each_passage_is_valid_plain_and_golden_without_rubs(t):
    text, plans = P.compose(t)
    arr = expand(parse_text(text, "x.sm"))
    assert [s.name for s in arr.timeline.sections] == [f"{v}_{s}" for v in P.VERSIONS for s in ("first", "second", "end")]
    assert not plans["plain"].moves and len(plans["golden"].moves) >= 3
    assert plans["golden"].golden_share <= .31
    assert plans["golden"].progression[-1][0] == plans["plain"].progression[-1][0]      # both end on the same chord
    if not t.get("bend"):
        assert plans["golden"].melody == plans["plain"].melody
    assert score.rubs(text) == []


def test_a_golden_chord_is_always_struck():
    t = next(x for x in TRACKS if x["name"] == "axis")
    _, plans = P.compose(t)
    plan = plans["golden"]
    segs = P.voiced(plan.progression)
    n = plan.sheet.beats
    notes = P.comp_part(segs, ("C" + "." * 15,), [(0.0, n)], plan.sheet.bar_beats)
    starts = {round(x.beat, 3) for x in notes}
    assert all(round(m.start, 3) in starts for m in plan.moves)
    assert all(x.beat + x.dur <= b + 1e-6 for x in notes for a, d, _, _ in segs for b in [a + d] if a <= x.beat < b - 1e-6)


def test_voices_move_little_into_a_golden_chord():
    segs = P.voiced([("G", 3), ("vCg/G", 1), ("C", 4)])
    assert all(max(abs(a - b) for a, b in zip(x[3], y[3])) <= 2.01 for x, y in zip(segs, segs[1:]))


def test_every_drum_lane_is_in_its_kit():
    for name, f in P.FEELS.items():
        if f.get("drums"):
            kit = {x.split("=")[0] for x in P.KITS[f["drums"][0]].split(" ") if "=" in x}
            for pattern in f["drums"][1:]:
                assert set(pattern or {}) <= kit, (name, set(pattern or {}) - kit)
