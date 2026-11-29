"""Run a whole-song operation over blocks of samples in threads (numpy and scipy release Python's lock).

Only for operations where each block's result is exactly what the whole array would give: elementwise arithmetic,
or a filter per channel."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

BLOCK = 1 << 17
THREADS = max(1, min(8, os.cpu_count() or 1))


def blocks(n: int, f) -> None:
    """Call f(i, j) for consecutive spans covering 0..n."""
    spans = [(i, min(i + BLOCK, n)) for i in range(0, n, BLOCK)]
    if len(spans) < 4 or THREADS == 1:
        for i, j in spans:
            f(i, j)
        return
    with ThreadPoolExecutor(THREADS) as ex:
        list(ex.map(lambda s: f(*s), spans))


def each(items, f) -> list:
    """[f(x) for x in items], in threads."""
    items = list(items)
    with ThreadPoolExecutor(max(1, min(THREADS, len(items)))) as ex:
        return list(ex.map(f, items))
