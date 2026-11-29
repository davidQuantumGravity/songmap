"""`preserve_contrast`: mastering gives back the section contrast it took away (docs/ENGINE.md §6)."""
import numpy as np

from songmap.export.qa import lufs, true_peak_db
from songmap.gui.project import parse_text
from songmap.mix.master import RIDE_DB, contrast_ride, master, section_loudness
from songmap.render import render

SR = 48000
SPANS = [(0, 6), (6, 12), (12, 18)]


def steps(db=(-22, -14, -5)):
    rng = np.random.default_rng(2)
    return np.concatenate([rng.standard_normal((6 * SR, 2)) * 10 ** (d / 20) * .5 for d in db])


def gaps(x):
    return np.diff(section_loudness(x, SPANS))


def test_it_restores_contrast_and_keeps_the_targets():
    x = steps()
    flat, kept = master(x), master(x, spans=SPANS, preserve_contrast=.5)
    before, a, b = gaps(x), gaps(flat), gaps(kept)
    assert (before - a).max() > .5                                  # the master squeezed the crescendo ...
    assert (before - b).max() < (before - a).max() - .4             # ... and the ride gives some of it back
    assert abs(lufs(kept) - -14) < .8 and true_peak_db(kept) <= -.99


def test_without_the_setting_or_within_the_allowance_nothing_changes():
    x = steps()
    assert np.array_equal(master(x), master(x, spans=SPANS))
    assert np.array_equal(master(x), master(x, spans=SPANS, preserve_contrast=40))


def test_the_ride_is_bounded_smooth_and_skips_silence():
    x = steps((-30, -6, -30))
    y = steps((-18, -18, -18))
    ride = 20 * np.log10(contrast_ride(x, y, SPANS, 1, ramp=2))
    assert np.abs(ride).max() <= RIDE_DB + 1e-9
    assert np.abs(np.diff(ride)).max() < 2 * RIDE_DB / SR           # no faster than the whole range in a second
    y[:6 * SR] = x[:6 * SR] = 0
    assert abs(20 * np.log10(contrast_ride(x, y, SPANS, 1, ramp=2)[SR])) < 1e-9


def test_a_song_can_ask_for_it():
    text = """song "C" 120 4/4 C seed=2 tail=1
inst keys=clean/organ bass=clean/bass
chords C F
a 2 | keys:hold dyn=p
b 2 | keys:comp bass:roots drums:full dyn=ff
c 2 | keys:hold dyn=p
mix drums 6 | bass 4
master lufs=-9%s
"""
    off, on = (render(parse_text(text % s, "c.sm")) for s in ("", " contrast=0"))
    assert np.array_equal(off.premaster, on.premaster) and not np.array_equal(off.audio, on.audio)
    pre, a, b = (section_loudness(x, [(t0, t1) for _, t0, t1 in off.section_spans()])
                 for x in (off.premaster, off.audio, on.audio))
    assert abs(b[1] - b[0] - (pre[1] - pre[0])) < abs(a[1] - a[0] - (pre[1] - pre[0]))
