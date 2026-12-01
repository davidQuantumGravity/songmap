"""Golden reharmonization of a melody with chords (docs/REHARM.md).

    sheet = leadsheet.load("tune.mxl")              # MusicXML -> melody, chords, meter, key
    plan = golden.reharmonize(sheet, "touched")     # golden chords only where the melody allows them
    text = score.write(sheet, ...)                  # plain / touched / steeped as one editable .sm
"""
