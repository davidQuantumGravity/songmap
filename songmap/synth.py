"""Synthesizing notes: one note here, or many at once in worker processes.

A note's sound depends only on its instrument and the `Note` (pitch, velocity, gate, seed, round-robin slot), so
notes can be made anywhere and in any order, and the result is sample-identical. Processes, not threads: the
instruments hold Python's lock for much of their work.

Workers are opt-in (`render(workers=...)`): starting a process re-imports the caller's main script on Windows and
macOS, which an unguarded script doesn't survive. The command line and the Studio turn them on.
"""
from __future__ import annotations

import atexit
import hashlib
import multiprocessing
import os
import pickle
import threading
from collections import deque
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .instruments.base import Note

CHUNK = 16                  # notes per task
START_AT = 120              # this many missing notes are worth starting the workers for (about 2 s) ...
USE_AT = 24                 # ... and this many are worth using workers that already run

_pool: ProcessPoolExecutor | None = None
_pool_size = 0
_lock = threading.Lock()


def auto_workers() -> int:
    """How many workers `workers="auto"` means: SONGMAP_JOBS, else up to 8, leaving a core free. 0 = none."""
    env = os.environ.get("SONGMAP_JOBS", "")
    if env.isdigit():
        return int(env)
    if multiprocessing.parent_process() is not None:      # already inside a worker (e.g. the textbook build)
        return 0
    return max(0, min(8, (os.cpu_count() or 1) - 1))


def synthesize(inst, note: Note, pan: float) -> np.ndarray:
    """One note's audio, with its continuous expression applied (what `render` places on the timeline)."""
    from .expression import apply
    from .render import declick
    y = inst.render_at_pan(note, pan, finish=declick) if hasattr(inst, "render_at_pan") else declick(inst.render(note))
    return apply(y, note)


# ------------------------------------------------------------------------------------------- in a worker
_ensembles: dict[str, object] = {}


def _work(song_key: str, song_blob: bytes, ident: tuple, inst_key: tuple, jobs: list[tuple[Note, float]]):
    """The audio of `jobs`, all played by one instrument; None if this process builds that instrument differently
    (a patch or calibration file changed since the worker started), so the caller makes the notes itself."""
    from .arrange.ensemble import Ensemble
    from .render import inst_key as key_of
    ens = _ensembles.get(song_key)
    if ens is None:
        if len(_ensembles) > 3:
            _ensembles.clear()
        ens = _ensembles[song_key] = Ensemble(pickle.loads(song_blob))
    inst = ens.instrument(*ident)
    if key_of(inst) != inst_key:
        return None
    return [synthesize(inst, note, pan) for note, pan in jobs]


# ------------------------------------------------------------------------------------------- in the caller
def _get_pool(workers: int) -> ProcessPoolExecutor:
    global _pool, _pool_size
    with _lock:
        if _pool is None or _pool_size < workers:
            if _pool is not None:
                _pool.shutdown(wait=False, cancel_futures=True)
            _pool = ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"))
            _pool_size = workers
        return _pool


def start(workers: int | str = "auto") -> None:
    """Start the workers now, so the first render doesn't wait for them (the Studio, at launch)."""
    n = auto_workers() if workers == "auto" else int(workers)
    if n > 1:
        for _ in range(n):
            _get_pool(n).submit(_hello)


def _hello() -> None:
    from . import render                                   # noqa: F401  (the imports are the slow part)


def shutdown() -> None:
    global _pool
    with _lock:
        if _pool is not None:
            _pool.shutdown(wait=False, cancel_futures=True)
            _pool = None


atexit.register(shutdown)


class Batch:
    """The missing notes of one render, made in workers and collected in the order they are needed.

    `missing` holds (key, ident, inst_key, note, pan) in playing order. Only a few chunks are in flight at a time,
    so the finished notes waiting to be placed stay few. A chunk that fails for any reason is simply absent: the
    renderer makes those notes itself, and any real error surfaces there."""

    def __init__(self, song, missing: list[tuple], workers: int):
        self.todo: deque = deque()
        self.flying: deque = deque()
        self.ready: dict = {}
        self.pool = None
        # notes whose curves point back at the arrangement stay with the caller
        missing = [m for m in missing if not m[3].curves]
        if workers < 2 or len(missing) < (USE_AT if _pool is not None else START_AT):
            return
        try:
            self.blob = pickle.dumps(song)
            self.song_key = hashlib.sha1(self.blob).hexdigest()
            self.pool = _get_pool(workers)
        except Exception:                                  # noqa: BLE001  (no workers here: render serially)
            return
        open_chunks: dict = {}
        for key, ident, ikey, note, pan in missing:
            c = open_chunks.get((ident, ikey))
            if c is None or len(c[2]) >= CHUNK:
                c = open_chunks[ident, ikey] = (ident, ikey, [])
                self.todo.append(c)
            c[2].append((key, note, pan))
        self.wanted = {m[0] for m in missing}
        self.limit = workers * 3
        self._submit()

    def _submit(self) -> None:
        while self.todo and len(self.flying) < self.limit:
            ident, ikey, notes = self.todo.popleft()
            try:
                f = self.pool.submit(_work, self.song_key, self.blob, ident, ikey, [(n, p) for _, n, p in notes])
            except Exception:                              # noqa: BLE001  (the pool broke)
                self._give_up()
                return
            self.flying.append((f, [k for k, _, _ in notes]))

    def _give_up(self) -> None:
        self.todo.clear()
        self.flying.clear()
        self.pool = None
        shutdown()

    def take(self, key) -> np.ndarray | None:
        """The note's audio, waiting for it if a worker has it; None if the caller must make it."""
        if self.pool is None and not self.ready:
            return None
        if self.pool is None or key not in self.wanted:
            return self.ready.pop(key, None)
        while key not in self.ready and self.flying:
            f, keys = self.flying.popleft()
            try:
                out = f.result()
            except Exception as e:                         # noqa: BLE001
                from concurrent.futures.process import BrokenProcessPool
                if isinstance(e, BrokenProcessPool):
                    self._give_up()
                    break
                out = None
            if out is not None:
                self.ready.update(zip(keys, out))
            self._submit()
        self.wanted.discard(key)
        return self.ready.pop(key, None)
