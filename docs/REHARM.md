# Golden reharmonization

[← SongMap](../README.md) · [All guides](../README.md#where-to-go-next) · Related: [Golden harmony](GOLDEN_HARMONY.md) · [Theory](GOLDEN_THEORY.md) · [Progressions](GOLDEN_PROGRESSIONS.md)

`songmap reharm` takes a melody with chord symbols (a MusicXML lead sheet) and puts golden chords only where the melody
allows them.

```bash
songmap reharm tune.mxl --bars 1-16 --style ballad
songmap gui songs/golden_reharm/tune.sm
```

It writes one editable score with three sections in the same arrangement: `plain` (the tune as written), `touched` (the best
one or two golden moments of each four-bar phrase; the melody is never altered) and `steeped` (every good moment; a short
melody note may bend by a sixth-step or two onto a golden chord tone). Only the harmony changes, so what you hear change is
the gold. The comments at the top of the score list every golden moment.

## What to aim for, and what the tool does today

The user prefers golden chords about 10–25% of the time, on syncopated off-beats or in quick pulses, comping and arpeggios,
short, right before a Western chord, and a bit quieter than the chords around them ([the composing guide](../.claude/skills/songmap-compose/reference/golden.md)).

The tool does not follow all of that yet. Measured on the fifteen tunes: `touched` uses 3–21% (14% on average), which suits;
`steeped` uses 8–41% (32%), which is too much for most. Golden chords mostly start on a beat (23 of 180 off the beat in
`touched`, 62 of 417 in `steeped`), last 0.8 s in the middle case, and are held at the level of the other chords. So start from
`touched`, then edit the score: shorten the golden chords, move them to off-beats, put them in a comping or arpeggio figure,
and ghost them.

## How a golden chord is chosen

1. **Proposals.** For each change X → Y, the passing engine (`theory/passing.py`) gives the golden chords on the path between
   them: one (`strict`), two (`pair`), or a bronze chord and a golden one (`cadence`). X can also bend into its golden
   projection (`colour`), which covers changes by a third, where no passing chord exists. A chord held two bars or more can
   swing out to its golden shade and back (`neighbour`).
2. **The melody decides.** Every melody note sounding over the golden chord is compared with its tones:

   | Distance | | |
   |---|---|---|
   | 0 | a chord tone | best, more so if held over from the Western chord |
   | 1–2 sixth-steps | a rub | never (in `steeped`, a note wholly inside the chord may bend onto it) |
   | 3 | a semitone clash | a cost that grows with its length |
   | 4 or more | free | allowed |

3. **Placement.** A golden chord takes the end of its chord's time, at most half of it, lasts long enough to hear, and must
   resolve: the tune's last chord stays as written. Repeating one golden chord or one kind of move costs points.
4. **Checks.** A chord over a held bass that would rub against its own tones takes its root in the bass. The command counts
   rubs between all sounding notes of the finished score; it should say 0.

Chords are simplified to their triads when the passing lines are computed. The basses are written out from the chosen chords,
so they always follow the harmony. Faders are set from the rendered stems so each melody sits the same way over its
accompaniment (`--no-balance` skips this).

## Lead sheets and rights

The reader takes `.mxl`, `.musicxml` and `.xml` files: the first part's first voice, its chord symbols, meter and key. Repeats
are not unfolded.

Check each tune's rights yourself. Collections that call themselves public domain can be wrong: OpenEWLD v0.1 keeps any song
one of whose authors died before 1948, which lets in songs still under US copyright, and some of its dates are wrong. In the
United States, compositions published in 1930 or earlier entered the public domain by 2026; other countries differ, and
recordings and later arrangements are separate.
