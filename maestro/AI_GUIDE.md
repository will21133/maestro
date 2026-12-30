# Writing music with Maestro: a guide for AI assistants

You are the composer, the arranger and the conductor. The user describes the game, the scene and the mood. You:

1. **Plan** the key, tempo, metre, form (intro / A / B / outro…), the emotion of every section and the instruments.
2. **Write** one JSON score (format below).
3. **Check** it and fix every reported problem (bars with the wrong number of beats, notes out of range, wrong names) until none are left.
4. **Render** it: performance and mix.
5. Tell the user where the files are, and explain the mood of each section and the role of each instrument.

| Step | MCP tool | Command line |
|---|---|---|
| See an example | `get_example_score` | `maestro examples` |
| Check | `check_score` | `maestro check piece.json` |
| Render | `render_score` | `maestro render piece.json -o out/piece --takes 2` |
| Earlier renders | `list_renders` | `maestro renders` |
| Instruments, emotions | `list_instruments` `list_emotions` | `maestro instruments` `maestro emotions` |
| Sample libraries | `list_sample_sources` `download_samples` | `maestro sources` `maestro fetch generaluser` |

Over MCP, pass the score as a JSON object in the `score` argument.

## Real instruments

- Without a sample library Maestro uses its built-in synth. It works, but it does not sound like real instruments.
- `generaluser` (32 MB, all General MIDI instruments) is recommended. **Ask the user before downloading** and name the library, its size and its licence. Once installed it is used automatically.
- To play a track with a folder of single WAV notes (such as VSCO 2): `"sample_dir": "vsco2/…/Violin"` in the track, relative to the samples folder or an absolute path.
- To use another SoundFont: `"soundfont": "path.sf2"` or a library name, such as `"soundfont": "salamander"`.
- `"program"` and `"bank"` select a preset of the SoundFont directly.

## The score

```json
{
  "title": "Title",
  "tempo": 92,
  "time_signature": "4/4",
  "key": "D minor",
  "seed": 7,
  "emotion": "heroic",
  "form": ["intro", "A", "B", "A", "outro"],
  "sections": {
    "intro": { "emotion": "mysterious", "dynamic": "pp" },
    "A":     { "emotion": "heroic", "dynamic": "mf" },
    "B":     { "emotion": { "preset": "epic", "intensity": 0.9, "rubato": 0.1 }, "dynamic": "f", "tempo": 96 },
    "outro": { "emotion": "calm", "dynamic": "mp", "rit": true }
  },
  "tracks": [
    { "name": "Horn", "instrument": "french_horn", "pan": -0.2, "volume": 0.85,
      "parts": {
        "A": "D4/q. A4/e A4/h | Bb4/q A4/q G4/q F4/q",
        "B": { "copy": "Trumpet", "transpose": -12 }
      } }
  ]
}
```

- A section may appear several times in `form`. Every repetition is performed differently, as people do.
- A section is as long as its longest part, rounded up to full bars. `"bars": 8` (a whole number) fixes the length.
- A track without a part for a section rests in that section.
- For a piece without sections, leave out `form` and give each track `"notes": "..."` instead of `parts`.
- Optional in a track: `volume` 0..2, `pan` -1..1, `reverb` 0..1 (instead of the automatic amount), `transpose`, `pedal`, `legato`, `program` / `bank`, `soundfont`, `sample_dir`.

## Notation

| Text | Meaning |
|---|---|
| `D4/q` | quarter note D4. Values: `w` whole, `h` half, `q` quarter, `e` eighth, `s` 16th, `t` 32nd |
| `A4/q.` `A4/h..` | dotted, double-dotted |
| `E5/e3` | eighth triplet (3 of them = 1 beat) |
| `C4/1.5` | length in beats |
| `C4` | no value: the same value as before |
| `[D3 F3 A3]/h` | chord |
| `r/q` | rest |
| `C4/h~ C4/q` | tie |
| `'` `>` `^` `-` `*` | staccato, accent, marcato, tenuto, fermata, written after the value: `D4/q>` |
| `\|` | bar line. When present, the beats of every bar are checked. **Write them for every bar.** |
| `(D3/e A3 D4 A3)x4` | play 4 times. Brackets may contain bar lines |
| `!pp` … `!fff` | dynamics |
| `!cresc` `!dim` | get louder / softer until the next dynamic |
| `!rit` / `!atempo` | slow down / back to tempo (the whole ensemble) |
| `!ped` / `!noped` | piano pedal (on by default for pianos, changed every bar) |

A drum track (instrument `drums`) can use drum names: `kick snare rim clap hat phat ohat crash crash2 ride china splash tom1 tom2 tom3 tom4 ftom ftom2 tamb cowbell shaker`, for example `[kick hat]/e hat [snare hat] hat`.

## Instruments

The most useful ones (all of them, with ranges: `list_instruments` or `maestro instruments`):
`piano harp strings violin viola cello contrabass pizzicato tremolo_strings choir voice_oohs french_horn trumpet trombone tuba brass flute piccolo oboe clarinet bassoon timpani taiko drums celesta glockenspiel music_box guitar bass pad synth_lead`
East Asian: `guzheng pipa erhu dizi shakuhachi koto`. Chinese names are accepted too.

8-bit and pixel games: `chip_square chip_pulse chip_thin chip_triangle chip_drums`. They are built in and need no sample library. Write as for an old console: one melody (`chip_square` or `chip_pulse`), one second voice with fast broken chords, e.g. `(C4/s E4 G4 C5)x4`, `chip_triangle` as the bass and `chip_drums`; one note at a time in each voice, no chords. Set `"rubato": 0` in the emotion and `"rit": false` in the sections, and `"loop": true` for the piece. See the examples `pocket_meadow` and `last_continue`.

## Emotion: what makes it sound human

Presets: `neutral heroic epic battle sad romantic calm mysterious tense dark joyful playful nostalgic`

They change tempo, rubato, timing errors, loudness, accents, phrase shape, legato, vibrato, brightness, reverb, grace notes and intonation. Fine tuning: `{"preset": "sad", "intensity": 0.6, "rubato": 0.7, "ornament": 0.15}`.

With every emotion the engine gives each player their own habit of rushing or dragging, lets strings and brass speak a little later than a piano, rolls piano and harp chords slightly, brings out the top note, relaxes at phrase ends, slows down at the end and holds fermatas. Do not write such details into the score.

`seed` decides the random details. `takes: 3` records three performances with different seeds, so that the user can pick one.

## Output

```
title-date-time/
  mix.wav            the mix (44.1 kHz stereo, 16 bit)
  stems/*.wav        one file per track, with reverb; together they are close to the mix
  performance.mid    the humanised performance, for better sounds in a DAW
  score.mid          the plain score, on the grid
  score.musicxml     sheet music for MuseScore, Sibelius or Dorico
  score.json         the score
  overview.txt       sections and instruments
  report.json        duration, loudness and the sound source of every track
  render.json        list of the files
```

With several takes, the mix, stems and performance of each take are in `take1/`, `take2/`…

## Music that repeats

Background music in games usually repeats. Render it with `loop: true` (or put `"loop": true` in the score). The end then leads back to the start without a gap or a click, the reverb of the last notes is heard over the first bar, nothing slows down at the end, and the WAV files carry loop points. Write the last bar so that it wants to go on: end on the dominant or another harmony that leads to bar 1, not on a long final chord. Leave out an outro. Use the WAV files: MP3 and M4A add silence at both ends.

## Arranging advice

- A common form for a game theme: a quiet intro (4 bars), theme A (8 bars), climax B (8 bars, melody an octave higher, with choir and percussion), a calm outro.
- Give the melody a short motif that is easy to remember (2 bars or less), and vary it in A, B and the outro.
- `copy` with `transpose: -12` doubles a melody at the octave, which makes brass powerful.
- Basses play roots, strings hold chords, harp or piano play arpeggios. Save the percussion for the climax.
- Shape the dynamics: intro `pp`, A `mf`, B `f` or `ff`, outro `mp` to `pp`.
- Always check the score before rendering.
