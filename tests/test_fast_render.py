"""Fast rendering: worker processes and the Studio's cache change how long a render takes, never what it sounds like."""
import os

import numpy as np
import pytest

from songmap import synth
from songmap.gui.project import parse_text
from songmap.render import RenderCache, render

SONG = """song "Fast" 120 4/4 C seed=5 tail=1
patch buzz o=osc(wave=saw) f=filter(cutoff=900) env=env(r=.1) amp=vca out=out
patch buzz o>f f>amp env>amp.gain amp>out
inst lead=clean/lead pad=clean/organ keys=clean/organ bass=clean/bass riff=patch/buzz
chords C Am F G
a 2 | keys:comp bass:roots drums:full lead:{deg: "=mf 0/4 2 4 2"} pad:hold dyn=mp<f
b 2 | keys:comp bass:pocket drums:half riff:{deg: "=f 0/8 2 4 7 4 2 0 2", oct: -1} dyn=f
mix keys -3 pan=.2 hall=.2 | lead 0 hall=.3 | pad -8 | riff -4 | bass -2 | drums -2
"""


def song(text=SONG):
    return parse_text(text, "fast.sm")


def same(a, b):
    return np.array_equal(a.audio, b.audio) and a.stems.keys() == b.stems.keys() and all(
        np.array_equal(a.stems[k], b.stems[k]) for k in a.stems)


@pytest.fixture(scope="module")
def plain():
    return render(song())


@pytest.fixture()
def workers(monkeypatch):
    monkeypatch.setattr(synth, "START_AT", 1)
    monkeypatch.setattr(synth, "USE_AT", 1)
    yield 2
    synth.shutdown()


# ------------------------------------------------------------------------------------------------ workers
def test_workers_give_the_same_samples(plain, workers, monkeypatch):
    made = []
    real = synth.synthesize
    monkeypatch.setattr(synth, "synthesize", lambda *a: made.append(1) or real(*a))
    r = render(song(), workers=workers)
    assert same(r, plain)
    assert not made and r.stats["notes_rendered"] > 60           # every note really came from a worker


def test_notes_with_expression_curves_stay_here(workers):
    text = SONG + "set expression={a: {lead: {volume: [[0, 0.2], [8, 1]]}}}\n"
    assert same(render(song(text), workers=workers), render(song(text)))


def test_a_worker_that_builds_another_instrument_is_not_trusted(plain, workers, monkeypatch):
    class Elsewhere(synth.Batch):
        def __init__(self, s, missing, n):
            super().__init__(s, [(k, i, ("stale",), note, p) for k, i, _, note, p in missing], n)
    monkeypatch.setattr(synth, "Batch", Elsewhere)
    assert same(render(song(), workers=workers), plain)


def test_a_broken_pool_falls_back(plain, workers, monkeypatch):
    monkeypatch.setattr(synth, "_work", _die)                     # workers exit on their first task
    assert same(render(song(), workers=workers), plain)


def _die(*_):
    os._exit(1)


def test_short_songs_start_no_workers(monkeypatch):
    monkeypatch.setattr(synth, "_pool", None)
    monkeypatch.setattr(synth, "_get_pool", lambda n: pytest.fail("started a pool"))
    render(song('song "S" 120 4/4 C\nchords C\na 1 | keys:hold\n'), workers=4)


def test_jobs_setting(monkeypatch):
    monkeypatch.setenv("SONGMAP_JOBS", "3")
    assert synth.auto_workers() == 3
    monkeypatch.setenv("SONGMAP_JOBS", "0")
    assert synth.auto_workers() == 0


# ------------------------------------------------------------------------------------------------ the Studio's cache
def test_a_full_cache_and_an_empty_one_agree(plain):
    cache = RenderCache()
    cold = render(song(), note_cache=cache)
    warm = render(song(), note_cache=cache)
    assert same(cold, warm) and warm.stats["notes_rendered"] == 0
    assert warm.stats["parts_kept"] == 6 and all(warm.stems[k] is cold.stems[k] for k in cold.stems)
    assert np.abs(cold.audio - plain.audio).max() < 1e-6


@pytest.mark.parametrize("old, new, changed", [
    ("0/4 2 4 2", "0/4 2 5 2", {"lead", "return_hall"}),             # notes
    ("cutoff=900", "cutoff=700", {"riff"}),                          # a patch's knob
    ("f>amp", "o>amp f>amp", {"riff"}),                              # a patch's wiring
    ("pad -8", "pad -9", {"pad", "return_hall"}),                    # a fader (the pad sends to the hall)
    ("lead 0 hall=.3", "lead 0 hall=.4", {"return_hall"}),           # a send
    ("mix keys", "inserts bass eq(lp=400)\nmix keys", {"bass"}),     # an insert
])
def test_an_edit_remakes_only_what_it_touches(old, new, changed):
    cache = RenderCache()
    a = render(song(), note_cache=cache)
    cache.prune(a.stems)
    text = SONG.replace(old, new)
    assert text != SONG
    b = render(song(text), note_cache=cache)
    assert {k for k in b.stems if b.stems[k] is not a.stems.get(k)} == changed
    assert same(b, render(song(text), note_cache=RenderCache()))


def test_sidechained_parts_follow_their_trigger():
    text = SONG + "set mix.pad.sidechain={from: kick, depth: 0.6}\n"
    cache = RenderCache()
    a = render(song(text), note_cache=cache)
    moved = text.replace("drums:full", "drums:half")
    b = render(song(moved), note_cache=cache)
    assert b.stems["pad"] is not a.stems["pad"] and b.stems["keys"] is a.stems["keys"]
    assert same(b, render(song(moved), note_cache=RenderCache()))


def test_tempo_length_and_seed_changes_remake_everything():
    cache = RenderCache()
    render(song(), note_cache=cache)
    for text in (SONG.replace('"Fast" 120', '"Fast" 96'), SONG.replace("b 2", "b 3"), SONG.replace("seed=5", "seed=6")):
        assert same(render(song(text), note_cache=cache), render(song(text), note_cache=RenderCache()))


def test_the_cache_stays_under_its_limit():
    small = RenderCache(max_bytes=1_000_000)
    edited = SONG.replace("0/4 2 4 2", "0/4 2 5 2")
    for text in (SONG, edited):
        assert same(render(song(text), note_cache=small), render(song(text), note_cache=RenderCache()))
        assert sum(y.nbytes for y in small.values()) <= 1_000_000


def test_prune_forgets_the_last_song():
    cache = RenderCache()
    render(song(), note_cache=cache)
    r = render(song('song "S" 120 4/4 C\nchords C\na 1 | keys:hold\n'), note_cache=cache)
    cache.prune(r.stems)
    assert set(cache.stems) == set(r.stems) and len(cache) < 12
    assert cache.bytes == sum(y.nbytes for y in cache.values())


def test_stem_loudness_is_measured_once(tmp_path, monkeypatch):
    from songmap.export import qa
    from songmap.gui import project
    monkeypatch.setattr(project, "CACHE", RenderCache())
    p = tmp_path / "m.sm"
    p.write_text(SONG, encoding="utf-8")
    pr = project.Project.open(str(p))
    first = pr.measure(pr.render())
    edited = pr.render(SONG.replace("0/4 2 4 2", "0/4 2 5 2"))
    calls = []
    real = qa.lufs
    monkeypatch.setattr(qa, "lufs", lambda *a: calls.append(1) or real(*a))
    after = pr.measure(edited)
    assert len(calls) == 3                                          # the lead, its hall, and the mix
    assert after["stems"]["drums"] == first["stems"]["drums"]


# ------------------------------------------------------------------------------------------------ measuring
def test_true_peak_and_k_weighting_match_scipy():
    from scipy.signal import lfilter, resample_poly
    from songmap.export import qa
    rng = np.random.default_rng(3)
    for n in (1, 7, 41, 5000, 400_000):
        x = rng.standard_normal((n, 2)) * .4
        up = resample_poly(x, 4, 1, axis=0)
        assert qa.true_peak_db(x) == pytest.approx(float(20 * np.log10(np.abs(up).max() + 1e-12)), abs=1e-9)
        assert np.array_equal(qa.k_weight(x), lfilter(*qa._K2, lfilter(*qa._K1, x, axis=0), axis=0))
