# SongMap: instructions for coding agents (Codex, Claude Code, OpenCode, ...)

SongMap is a from-scratch Python music engine. Songs are short text files (`.sm`, the SongMap language; YAML also works) that compile to a song tree. The engine expands that tree into notes and renders audio, stems and frame-accurate cues for videos.

## Writing or revising music

Follow **[.claude/skills/songmap-compose/SKILL.md](.claude/skills/songmap-compose/SKILL.md)**. It covers:
- the composing method and the "lifelike, not robotic" checklist;
- the `.sm` format;
- an index of craft references (`reference/`: emotion recipes, harmony, melody, rhythm, instruments and arrangement);
- three complete, rendered example scores (`examples/`).

Its catalog, [catalog.txt](.claude/skills/songmap-compose/catalog.txt), lists every style, instrument and event you may use. In short:

1. `songmap describe --compact`: read the catalog and use only its names.
2. Spot the video. Frames per bar = `fps × beats_per_bar × 60 / tempo`, which is 60 at 120 BPM, 4/4, 30 fps.
3. Write `songs/<collection>/<name>.sm`: header lines, then one line per section, `name bars | parts | !events`. Songs live in the repo, never in temp folders. Every file under `songs/` appears in the textbook's Songbook (appendix H) for the user to review.
4. `songmap check FILE`: fix each error as its suggestion says, until it prints `ok:` with the right frame count.
5. `songmap listen FILE`: the automated ear. Fix the clashes, crowding and repetition it reports.
6. `songmap render FILE -o songs/<collection>/renders/<name>`, then read `review.json` and `qa.json`, look at `qa.png`, and revise by replacing section lines.

**Golden chords.** In Western-led music keep them to about 10–25% of the time: short, a bit quieter than their neighbours, on syncopated off-beats or in quick pulses, comping and arpeggios, right before a Western chord. Use strong beats less often, and keep strings on them soft. Read [golden.md](.claude/skills/songmap-compose/reference/golden.md) first.

Express music as song-map text. Don't change engine code to get a musical result.

## Working on the engine

- **Setup:** `python -m venv .venv`, then `.venv/Scripts/pip install -e .[dev,gui]` (or `.venv/bin/pip`).
- **Tests:** `python -m pytest -q`. Use `-m "not port"` to skip the render-vs-original-audio checks, which need `assets/oct13`.
- **Golden digests:** the event-list hashes of every example live in `tests/golden/`. A change that moves notes must be deliberate: rerun `python tools/update_golden.py` and say why in the commit.
- **Layout:** `docs/ENGINE.md` §2.
  - Parsers are in `songmap/parse/` (`lang.py` reads `.sm`, `yaml_form.py` reads YAML, `fmt.py` prints both).
  - `songmap/arrange/expand.py` turns the song tree into notes, and `songmap/render.py` turns notes into audio.
- **Conventions:**
  - **Seeds** come from `zlib.crc32` of names (`expand.seed_for`), never Python's `hash()`.
  - **Errors** are a `SongError` with file, line and a suggestion (`did_you_mean`).
  - **Pitch** is float MIDI, and pitch-class math goes through `songmap/theory/tuning.py`, so don't hard-code 12.
  - **Styles** are data, in `songmap/arrange/patterns/<role>/*.yaml`.
- **Docs:**
  - `docs/LANGUAGE.md`: the language and its decisions;
  - `docs/COMPACT_FORMAT.md`: the `.sm` grammar;
  - `docs/SONGMAP_SPEC.md`: the YAML form;
  - `ROADMAP.md`: what is built and what is next.
