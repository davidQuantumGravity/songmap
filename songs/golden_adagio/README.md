# Golden Adagio - Beyond the Veil

A five-minute orchestral piece developed from the user's chosen **B, Forward Lilt**. Western harmony occupies 75% of the scored duration; golden sevenths and ninths occupy 25%, distributed throughout. The illustrated player shows each instrument's performed notes, a compact current-bar timeline, and the chord-following binaural pairs.

Open the [illustrated player](index.html) or the [editable score](beyond_the_veil.sm).

`beyond_the_veil.sm` contains 96 bars at 80 BPM in 36-ET, followed by a twelve-second tail: exactly 300 seconds. `tools/compose_beyond_the_veil.py` transcribes the authored full-form notes and expression for each of the eight parts. It checks bar arithmetic and expands explicitly chosen voicings; it does not invent the music or alter the audio engine. The first eight violin bars preserve the selected B's pitches and rhythms.

The key route is D minor, F major, A-flat major, a D-minor memory, A major, and D major. Violin carries the principal line; cello takes it at 2:24. The major return begins at 3:12 and the broad apex at 4:00. Golden altered tones replace their nearby Western counterparts during the golden bar, then resolve into a familiar chord. Ordinary semitone suspensions and the internal close relationships of seventh/ninth harmony are retained.

Seven recorded instruments are used within their sample ranges: violins, cello, bowed double bass, flute, horn, folk harp and grand piano. A restrained synthesized organ extends the chapel passages. The supporting cello, winds and organ were lowered after the first ensemble balance check. Each instrument has its own note and expression pass, entrances, rests and developing role. This original melody responds to the requested broad string adagio character without quoting an existing work.

The binaural layer follows all 96 chords, Western as well as golden. Four or five audible low centers match current chord tones actually played in the bar. They are octave-folded pitch classes: most reduce upper notes, while a bass-only root can be represented above its fundamental in its harmonic octave class. Every beat difference is a further five-octave reduction of its own center: `difference = carrier_hz / 32`, configured as `beat=octave octaves=5`. The divisor stays constant through all chords and keys; no independent fixed-Hz ladder or section-rate ramps remain. The differences span 4.0879–15.7339 Hz. The level is 15 LU below the instrumental bed, with short chord-change crossfades and a final fade.

Full piece, uncarved instrumental bed and isolated positive pairs are available as MP3 and WAV under `renders/beyond_the_veil/`. They use the same master gain. The full mix uses the carved bed, so the two comparison files do not add exactly to it. `performance.json` is generated from performed notes and the renderer's actual frequency curves.

Reproduce rendering and packaging with `.venv/Scripts/python tools/package_golden_adagio.py --render`; this uses in-memory stems without large float WAV intermediates. Alternatively export stems with the normal render command, then run the helper without `--render`. `full_verification.json` records the selected-theme match, harmonic-duration audit, pitch ranges, close intervals, note-derived rate audit, signal measurements and render hashes. `browser_verification.json` records real-browser playback, note display, image loading, seeking, version switching and mobile checks. The instrumental event digest is unchanged by the beat correction; the former fixed-rate score and full/pair MP3s are preserved under `archives/binaural_fixed_rate_20261024/golden_adagio/`. Technical checks do not establish listening approval.

The original controlled A/B audition remains in `motif_ab_studio.sm`. Each alternative is 24 seconds over identical accompaniment, with a three-second reset between them. A is broad and stepwise; B has more pickup motion. The user selected **“B — more forward motion.”** The common master preserves expressive melodic dynamics; it is not an exact sample-by-sample loudness match.

Portraits in `assets/` are AI-generated instrument illustrations; sample attribution is in each render's `LICENSES.md`.

The local preview runs with `.venv/Scripts/python tools/serve_music.py 56855`. It uses Studio's installed web stack for byte-range audio seeking and follows the generated textbook junction. The old custom preview handler showed intermittent transfer resets during the illustrated-player checks; both this player and the preceding cathedral player passed after the serving-stack change. Temporary diagnostic servers were stopped.

After packaging, the regenerable float WAV stems were removed to reclaim about 1.15 GB on the full drive. The three complete five-minute WAV/MP3 versions, score, QA, illustrations and frequency/score audits remain. Rendering the editable score regenerates the stems needed by the packaging script.
