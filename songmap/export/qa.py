"""Loudness (ITU-R BS.1770-4), true peak, band balance and the QA report an LLM reads instead of listening."""
from __future__ import annotations

import numpy as np
from numba import njit
from scipy.signal import firwin, lfilter

from ..instruments.dsp import SR, as_stereo, n_samples
from ..mix.parallel import blocks, each


_K1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])


_K2 = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])


def k_weight(x: np.ndarray) -> np.ndarray:
    assert SR == 48000, "K-weighting constants are for 48 kHz"
    x = as_stereo(x)
    y = np.empty(x.shape)

    def channel(c):
        y[:, c] = lfilter(*_K2, lfilter(*_K1, x[:, c]))
    each(range(x.shape[1]), channel)
    return y


def lufs(x: np.ndarray, weighted: np.ndarray | None = None) -> float:
    """Integrated loudness, gated (absolute -70 LUFS, relative -10 LU). `weighted`: k_weight(x), if at hand."""
    y = k_weight(x) if weighted is None else weighted
    blk, hop = n_samples(0.4), n_samples(0.1)
    if len(y) < blk:
        return -70.0
    power = np.empty(len(y))

    def square(i, j):
        power[i:j] = (y[i:j] ** 2).sum(1)
    blocks(len(y), square)
    cs = np.concatenate([[0.0], np.cumsum(power)])                # block power from a running sum
    starts = np.arange(0, len(y) - blk + 1, hop)
    ms = (cs[starts + blk] - cs[starts]) / blk
    l = -0.691 + 10 * np.log10(ms + 1e-15)
    ms = ms[l > -70]
    if not len(ms):
        return -70.0
    rel = -0.691 + 10 * np.log10(ms.mean()) - 10
    ms = ms[(-0.691 + 10 * np.log10(ms)) > rel]
    return float(-0.691 + 10 * np.log10(ms.mean()))


_OVER = 4                                                         # true peak: the 4x oversampled signal's peak
_TAPS = firwin(2 * 10 * _OVER + 1, 1 / _OVER, window=("kaiser", 5.0)) * _OVER     # as scipy's resample_poly


@njit(cache=True, nogil=True)
def _peak(x, h, over, start, end):
    """The largest |sample|, from input sample start to end, of x upsampled by `over` with the (odd-length, centred)
    low-pass h. (Blocks run in our own threads: numba's parallel loops must not be entered by two threads at once.)"""
    n, ch = x.shape
    half = (len(h) - 1) // 2
    best = 0.0
    for i in range(start, end):
        for phase in range(over):
            at = i * over + phase + half                          # tap k of h meets x[(at - k) / over]
            lo = max(0, -((len(h) - 1 - at) // over))
            hi = min(n - 1, at // over)
            for c in range(ch):
                acc = 0.0
                for j in range(lo, hi + 1):
                    acc += x[j, c] * h[at - j * over]
                if abs(acc) > best:
                    best = abs(acc)
    return best


def true_peak_db(x: np.ndarray) -> float:
    x = np.ascontiguousarray(as_stereo(x), dtype=np.float64)
    found = [0.0]
    blocks(len(x), lambda i, j: found.append(_peak(x, _TAPS, _OVER, i, j)))
    return float(20 * np.log10(max(found) + 1e-12))


def band_balance(x: np.ndarray) -> dict:
    m = as_stereo(x).mean(1)
    spec = np.abs(np.fft.rfft(m * np.hanning(len(m)))) ** 2
    f = np.fft.rfftfreq(len(m), 1 / SR)
    tot = spec.sum() + 1e-12
    return {"low": float(spec[f < 250].sum() / tot), "mid": float(spec[(f >= 250) & (f < 4000)].sum() / tot),
            "high": float(spec[f >= 4000].sum() / tot)}


def qa(x: np.ndarray, sections: list[tuple[str, float, float]] = ()) -> dict:
    x = as_stereo(x)
    rep = {"lufs": round(lufs(x), 2), "true_peak_db": round(true_peak_db(x), 2),
           "clipped_samples": int(np.sum(np.abs(x) >= 0.999)),
           "seconds": round(len(x) / SR, 3), "sections": []}
    for name, t0, t1 in sections:
        seg = x[int(t0 * SR):int(t1 * SR)]
        rms = float(10 * np.log10(np.mean(k_weight(seg) ** 2) * 2 + 1e-12) - 0.691) if len(seg) else -99
        rep["sections"].append({"name": name, "start": t0, "loudness": round(rms, 1),
                                **{k: round(v, 3) for k, v in band_balance(seg).items()},
                                "silent": rms < -50})
    return rep
