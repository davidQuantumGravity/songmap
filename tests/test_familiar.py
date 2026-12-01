"""The familiar songs (tools/familiar.py): the scores follow the listening feedback on golden chords."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import familiar as F  # noqa: E402
from familiar_classical import lily  # noqa: E402

from songmap.arrange.expand import expand  # noqa: E402
from songmap.gui.project import parse_text  # noqa: E402
from songmap.reharm import score  # noqa: E402

TRACKS = F.tracks()
# golden paths take seconds per chord pair until they are cached
CHECKED = [t for t in TRACKS if t["id"] in ("fastcar", "elise")] if os.environ.get("CI") else TRACKS


@pytest.mark.parametrize("t", CHECKED, ids=lambda t: t["id"])
def test_a_little_gold_off_the_beat_before_a_western_chord(t):
    text, facts = F.compose(t)
    expand(parse_text(text, "x.sm"))
    assert score.rubs(text) == []
    prog, gold = facts["golden"]["progression"], facts["golden"]["gold"]
    total = sum(d for _, d in prog)
    assert abs(total - sum(d for _, d in facts["plain"]["progression"])) < 1e-6
    assert .10 <= sum(e - s for s, e, _, _ in gold) / total <= .25
    bb = t["meter"][0] * 4 / t["meter"][1]
    pulse = 1.5 if t["meter"][1] == 8 else 1.0
    assert all(abs(s % bb / pulse - round(s % bb / pulse)) > 1e-3 for s, *_ in gold)
    assert all(e - s <= 1.0 + 1e-6 for s, e, _, _ in gold)
    ends = {round(e, 4) for _, e, _, _ in gold}
    assert not ends & {round(s, 4) for s, *_ in gold}                     # each leads into an ordinary chord
    assert facts["golden"]["progression"][-1][0] == facts["plain"]["progression"][-1][0]


def test_the_songs_differ():
    modern = [t for t in TRACKS if "voices" not in t]
    assert len(modern) == 11 and len(TRACKS) == 15
    assert len({t["inst"].get("lead") for t in modern}) >= 10
    assert len({tuple(s["bars"] for s in t["sections"]) for t in modern}) >= 6
    assert len({tuple(s["parts"].get("bass") for s in t["sections"]) for t in modern}) == 11


def test_golden_comping_is_softer_than_its_neighbours():
    t = next(x for x in TRACKS if x["id"] == "lucky")
    spans, secs, tunes = F.layout(t)
    gold, _ = F.choose_gold(t, F.sheet_of(t, spans, tunes), spans, secs, tunes)
    notes = F.parts_of(t, F.gilded(spans, gold), spans, secs, tunes, gold)["gtr"]
    inside = [n.vel for n in notes if any(s - 1e-6 <= n.beat < e - 1e-6 for s, e, _, _ in gold)]
    assert inside and max(inside) < .5 < min(n.vel for n in notes if n.vel not in inside)


def test_lilypond_reading():
    assert lily("r8 <f af> <f' af>~ <f af>4.", 60) == [(.5, .5, (65,)), (.5, .5, (68,)), (1.0, 2.0, (77,)), (1.0, 2.0, (80,))]
    assert lily(r"\times 2/3 {gis8 cis e} gis,4", 60)[-1] == (1.0, 1.0, (56,))
    assert lily("a,16 e a r c''8") == [(0, .25, (45,)), (.25, .25, (52,)), (.5, .25, (57,)), (1.0, .5, (72,))]
