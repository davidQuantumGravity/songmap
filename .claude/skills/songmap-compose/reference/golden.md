# Golden harmony in a Western song (36-ET)

Golden chords are stacked golden thirds: 11 sixth-steps, 1/3 semitone flatter than a major third. They live in
`tuning=36edo` (on the `song` line). Theory: `docs/GOLDEN_THEORY.md` and `docs/GOLDEN_BLENDING.md`. Five worked songs,
each built on one technique below, are in `songs/golden/`.

This reference focuses on Western-led blending. Long golden-home passages can use ordinary instruments; follow the requested pitch/timbre boundary. For the user's melody, balance, suspension and binaural feedback, read [listening-feedback.md](listening-feedback.md).

## How much gold, where and how loud (this user's taste)

Listening feedback, December 2026, after two A/B collections of original against golden versions. Use these as the defaults for Western-led music. A brief that asks for a golden home or a set blend comes first.

| | Default | Why |
|---|---|---|
| **How much** | Golden chords sound about 10–25% of the time | The user loves this range. At 30–50% it is too much. |
| **Where** | Right before a Western chord arrives | The golden chord is the last thing heard before home. Let the Western chord have the strong beat. |
| **Which beats** | Syncopated off-beats: the "and" of 2 or 4, a late 16th | Use a downbeat or beat 3 less often, as an exception with a reason. |
| **What plays it** | Quick pulses, comping hits, arpeggio notes | A short gesture inside the groove, not a held block of harmony. |
| **How long** | Short: an 8th, a 16th or two, at most about a beat | Don't stay on it. Use a longer one rarely and on purpose. |
| **How loud** | When in doubt, a bit quieter than the chords around it | Gold that is too loud is jarring, above all in shrill strings. |

**Strings and other bright voices.** A loud, high or bright string section on a golden chord is the case the user named as jarring. Give the gold to piano, electric piano, guitar, harp or low strings, or keep the strings lower, softer and darker there. Check the passage itself, not the whole song's level.

**A quiet golden hit has to be written.** `comp` and `pulse` strike every chord change and accent it, so a golden chord comes out louder than its neighbours (velocity .63 against .55 in `comp`). `hold` plays it as loud as the rest. Write a `rel:` figure with the golden hit as a ghost, in parentheses, or lower it with `vel`. These four passed `check` and `rubs`; each golden hit sounds about half as hard as the chords around it, except in the arpeggio:

```
# one off-beat push: gold on the "and" of 4, then G on the downbeat
keys:{rel: "[R,3,5]/4 r/8 [R,3,5]/8 r/4 [R,3,5]/8 ([R,3,5]/8)"} chords="F:0.875 vF#g:0.125 G:1"
# syncopated comping: gold on the "and" of 2 and of 4
keys:{rel: "[R,3,5]/4. ([R,3,5]/8) [R,3,5]/4. ([R,3,5]/8)"} chords="C:0.375 vFg/C:0.125 F:0.375 vCg/F:0.125 C:1"
# two quick pulses: the escalator as 16ths
keys:{rel: "r/8 [R,3,5] r [R,3,5] r [R,3,5] r ([R,3,5]/16) ([R,3,5])"} chords="F:0.875 vF#g:0.0625 ^F#g:0.0625 G:1"
# arpeggio: its last two 16ths turn golden
harp:{rel: "R/16 3 5 R+ 3+ R+ 5 3 R 3 5 R+ 3+ R+ 5 3"} chords="C:0.875 vFg/C:0.125 F:1"
```

**Measure it** before handing a song over. This prints the golden share, the longest golden chord and how many start on a downbeat. It counts by chord symbol, so altered spellings such as `C(v3,^5)` are missed.

```python
import sys
from songmap.parse import load
from songmap.arrange.expand import expand
from songmap.visual.score import score_of
s = score_of(expand(load(sys.argv[1])))
gold = [c for c in s.chords if c.kind in ("golden", "bronze")]
bars = {round(b, 3) for b in s.bars}
print(f"{100 * sum(c.end - c.start for c in gold) / sum(c.end - c.start for c in s.chords):.0f}% golden; {len(gold)} chords, "
      f"longest {max((c.end - c.start for c in gold), default=0):.2f} s, {sum(round(c.start, 3) in bars for c in gold)} on a downbeat")
```

For comparison: in the 48 progressions the user heard, gold took 20% of the time on average but only 28 of 473 golden moments began off the beat. The `steeped` tunes averaged 32%, and 13 of the 15 were over 25%. So the amount was about right in the first set, and the rhythm is what to change.

## Spelling

| Write | Meaning |
|---|---|
| `Cg`, `Cg7` | golden triad, golden seventh (the golden 7th is exactly a 12-ET major 7th) |
| `Cmaj9(v3,^5,^^9)` | verified golden ninth: 0,11,22,33,44 sixth-steps; `g9` is not a supported shorthand |
| `Cs`, `Cz` | silver (0-10-20), bronze (0-13-26) |
| `^C`, `vEb`, `^F#m` | roots a sixth-step up or down; also on notes and degrees: `^c4`, `v3/4` |
| `Am(^3)`, `C(v3,^5)` | alterations by sixth-steps |
| `~`, `~g` in a progression | a placeholder the passing engine fills: `~` = strict (one golden chord), `~g` = natural (two in a row) |
| `vCg/G` | slash chords work as usual |

## Golden scales and modes (for `key=` and deg notes)

`key="C golden7"` (C C# vE vF ^G ^Ab B), `golden10`, `golden13`, `golden_penta` (C D vF ^G ^A). The modes of golden7 and
golden10 are named by their chain window b|a (textbook Chapter 36): `golden7_60` (brightest) … `golden7_33` (= golden7, the
golden Dorian) … `golden7_06` (darkest); `golden10_36` is the "35" decatonic, `golden10_63` the "53". Inside a single golden7 or golden10 collection, no two notes are a sixth-step or two apart, so notes confined to that same collection avoid those particular rubs. This does not establish melodic quality or resolve ordinary semitone suspensions.
`songs/epic/a_comma_higher.sm` walks all seven golden7 modes on C.

## Techniques that blend well (each worked in `songs/golden/`)

The bar lengths below show each move plainly. In a real part, shorten the golden chord and place it as the section above says.

1. **Passing chords** (`01`). On an off-beat or weak beat between I–IV, IV–I, V–I, I–V: `C:0.75 ~:0.25 F:1`. The golden escalator for IV–V:
   `F:0.5 ~g:0.25 ~g:0.25 G:1`. Golden authentic cadence: `G:0.5 vEbz/G:0.25 vCg/G:0.25 C:1`.
2. **Deceptive sparkle** (`02`). `D:0.75 ~g:0.125 ~g:0.125 Em:1` gives D – vEbg – Ebg – Em, and a `rel:` bass on 8ths
   climbs D – vEb – Eb – E.
3. **Colour chords** (`03`). A diatonic chord bends into its golden projection just before the next chord. The songs hold it for half a bar
   or more; prefer a beat or less (`Fmaj7:0.75 Fg:0.25`, or an off-beat 8th): `Fmaj7:0.5 Fg:0.5`,
   `E7:0.5 Eg:0.5`, `Am:1 vAg:1`. One note stays and two bend by a sixth-step. Golden Picardy: `Am:0.5 Am(^3):0.5 Ag:1 A:1`.
4. **Golden Andalusian** (`04`). `Am:0.5 ~g:0.25 ~g:0.25 G:0.5 ~g:0.25 ~g:0.25 F:0.5 vF:0.25 ^E:0.25 E:1`. Play it plain
   first, so the ear knows the cadence.
5. **Pivot between layers and golden home** (`05`). C major and `^Eb` major share Fg and Gg: `F:0.5 Fg:0.5 ^Fm:1 ^Bb7:1 ^Eb:1`,
   then `key=^Eb` re-keys the theme. For a golden home, optionally use `clean/golden_pad` and `clean/glass` and breathe along
   the circle (`^Ebg ^Ebg7 Gg Gg7 ...`), then return through a Western visitor (`Gg G7 | C`).
   Golden giant steps: `C:1 ~:0.5 Ab:1 ~:0.5 E:1 ~:0.5 C:1.5`.

## Rules that keep it tasteful

- **Passing color or harmonic home.** In a Western-led passage, keep golden gestures short, syncopated, quiet and just before a Western chord (see the first section). Longer suspensions, golden sections and golden-home pieces are valid when the brief asks for them and their preparation, phrasing and destination support them. Their timbres need not have golden spectra.
- **Give golden melodic tones a role.** A rest or shared tone can bridge a chord bend: C over vFg/C, F over Fg, E over Eg and vAg. An explicitly voiced golden melody can also prepare and resolve altered tones. Adjust incompatible accompaniment tones together with the melody. `rel:` follows declared chord tones; absent extensions can fall back to Western intervals, so inspect the expanded pitches.
- **Everything that sounds must change chord with it.** Use the voiced styles (`hold`, `comp`, `pulse`, `bassline`,
  `top`) or `rel:` figures. A `pad:warm` or a whole-bar `rel` pad keeps ringing the old chord into the golden one. Give
  comping a strike where a colour chord starts, or the bend goes unheard; a ghosted strike is enough.
- **Write figures a full bar long.** A `rel:` figure shorter than a bar is padded with rest to a whole bar, not repeated:
  `"[R,3,5]/2"` strikes once per bar and misses a chord change on beat 3. Write `"[R,3,5]/2 [R,3,5]"`.
- **Section ends.** A `~` at the end of a progression resolves toward the progression's *first* chord, because it loops.
  Spell the golden chords out (`vCg/G`) when the next section starts somewhere else.
- **Pitch clarity.** Stable presets such as `keys/still`, `epiano/still`, `pad/still`, `string_pluck/still` and `clean/*` can expose sixth-step motion. Recorded voices are also valid; inspect their natural vibrato and tuning. Detune and pitch drift can obscure close pitch changes. `master clean` preserves the spectrum without added compression or saturation.
- **Check for rubs.** `python tools/rubs.py song.sm --min 0.25` lists notes 33 or 67 cents apart that overlap. Fix
  everything except one-beat golden chords over a held bass (the "golden six-four" pedal, which the theory treats as idiomatic).
  `--semis` also lists semitone clashes.

## Levels (measured in these songs; adjust from `qa.json` stems)

These are historical faders from the worked examples, not transferable loudness targets: `epiano/still` about `-14`, `pad/still` about `-24`, `clean/lead` `+14` to `+18`, `clean/glass` doubling about `-10`, and `clean/golden_pad` alone about `-12`. Rebalance each voice from its current rendered stem and ensemble context. Do not automatically apply the old lead boost to a lyrical or calming melody; this user found earlier leads too loud and shrill. Named parts need a reverb send when desired (`hall=.25`).
