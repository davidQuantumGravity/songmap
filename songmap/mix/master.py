"""Mastering chains: `master()` (glue, loudness target, limiter) and `master_legacy()` (synth_v0's)."""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfilt

from ..export.qa import k_weight, lufs, true_peak_db
from ..instruments.dsp import SR, as_stereo, eq
from .fx import compressor, limiter


def master_legacy(mix: np.ndarray, fade: float = 2.5) -> np.ndarray:
    """synth_v0's master, kept for the port check (`master: legacy`): 28 Hz high-pass, peak
    normalize, tanh saturation, 2.5 s fade-out, x0.89 (about -1 dBFS peak)."""
    y = sosfilt(butter(2, 28, "high", fs=SR, output="sos"), as_stereo(mix), axis=0)
    y = y / (np.max(np.abs(y)) + 1e-9)
    y = np.tanh(y * 1.6) / np.tanh(1.6)
    fo = min(int(fade * SR), len(y))
    y[len(y) - fo:] *= np.linspace(1, 0, fo)[:, None]
    return y * 0.89


def master_clean(mix: np.ndarray, ceiling_db: float = -1.0) -> np.ndarray:
    """`master: clean`: peak-normalize only. No EQ, compression, limiting or saturation, so the
    instruments' exact partials and the tuning's beats reach the listener unaltered."""
    y = as_stereo(mix)
    return y / (np.max(np.abs(y)) + 1e-12) * 10 ** (ceiling_db / 20)


RIDE_DB = 2.0                      # the most a section is raised or lowered to restore contrast


def section_loudness(x: np.ndarray, spans) -> np.ndarray:
    """Each span's K-weighted loudness (LUFS, ungated), as the QA report measures sections."""
    kw = k_weight(x)
    return np.array([10 * np.log10(np.mean(kw[int(a * SR):int(b * SR)] ** 2) * 2 + 1e-12) - 0.691 if int(b * SR) > int(a * SR)
                     else -120.0 for a, b in spans])


def contrast_ride(before: np.ndarray, after: np.ndarray, spans, allow_db: float, ramp: float) -> np.ndarray | None:
    """The gain curve that gives back the contrast between neighbouring sections that mastering took away
    (ENGINE.md §6), or None if no pair lost more than `allow_db`. At most +-RIDE_DB, with ramps of `ramp` seconds."""
    spans = [(a, min(b, len(after) / SR)) for a, b in spans if a < len(after) / SR]
    pre, post = section_loudness(before, spans), section_loudness(after, spans)
    heard = np.minimum(pre, post) > -50
    lost = [abs(pre[i + 1] - pre[i]) - abs(post[i + 1] - post[i]) for i in range(len(spans) - 1) if heard[i] and heard[i + 1]]
    if not lost or max(lost) <= allow_db:
        return None
    d = pre - post
    d = np.where(heard, np.clip(d - np.median(d[heard]), -RIDE_DB, RIDE_DB), 0.0)
    ts, gs = [], []
    for (a, b), g in zip(spans, d):                            # flat inside each section, sloping across the joins
        r = min(ramp, b - a) / 2
        ts += [a + r, b - r]
        gs += [g, g]
    return 10 ** (np.interp(np.arange(len(after)) / SR, ts, gs) / 20)


def master(mix: np.ndarray, target_lufs: float = -14.0, ceiling_db: float = -1.0, glue: bool = True, *,
           spans=(), preserve_contrast: float | None = None, ramp: float = 2.0) -> np.ndarray:
    """High-pass, gentle glue compression, tilt EQ, loudness normalize, limit. `preserve_contrast`: the most dB of
    contrast between neighbouring sections (`spans`, in seconds) this may take away; more is given back."""
    y = eq(as_stereo(mix), "lowshelf", 30, -12, 0.7)          # clear sub rumble
    if glue:
        y = compressor(y, threshold_db=-20, ratio=2.0, attack=0.03, release=0.2, knee_db=8)
    y = _loud(y, target_lufs, ceiling_db)
    if preserve_contrast is not None and len(spans) > 1:
        ride = contrast_ride(mix, y, spans, preserve_contrast, ramp)
        if ride is not None:
            y = _loud(y * ride[:, None], target_lufs, ceiling_db)
    return y


def master_song(arr, mix: np.ndarray, mode: str | None = None) -> np.ndarray:
    """Master a song's mix as its `master` line says (`mode` overrides the line's)."""
    m = arr.song.master
    mode = mode or m.mode
    if mode == "legacy":
        return master_legacy(mix)
    if mode == "clean":
        return master_clean(mix, m.ceiling_db)
    tl = arr.timeline
    return master(mix, m.target_lufs, m.ceiling_db, glue=m.glue != "none", preserve_contrast=m.preserve_contrast,
                  spans=[(tl.beat_to_sec(s.start), tl.beat_to_sec(s.end)) for s in tl.sections],
                  ramp=60 / arr.song.tempo * arr.song.meter[0] * 4 / arr.song.meter[1])


def _loud(y: np.ndarray, target_lufs: float, ceiling_db: float) -> np.ndarray:
    """Normalize to the loudness target under the limiter and the true-peak ceiling."""
    loud = lufs(y)
    for _ in range(3):                                         # converge: limiting lowers loudness
        y = y * 10 ** ((target_lufs - loud) / 20)
        y = limiter(y, ceiling_db - 0.5)
        loud = lufs(y)
        if abs(loud - target_lufs) < 0.3:
            break
    tp = true_peak_db(y)                 # sample-peak limiter lets inter-sample overs through;
    if tp > ceiling_db:                  # trim them (Phase 4: oversampled true-peak limiter)
        y = y * 10 ** ((ceiling_db - tp) / 20)
    return y
