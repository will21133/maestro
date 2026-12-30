# Maestro: game music from a written score

Music for your game when you cannot compose and have no budget for a composer. An AI assistant writes the notes, and Maestro plays them with samples of real instruments. Free, for Mac and Windows.

[**Download**](https://github.com/will21133/maestro/releases/latest) · [中文](docs/README.zh-CN.md)

![The Maestro app with an orchestral theme: instruments by section, the mood of every section, and the finished render](docs/images/app.jpg)

Listen before you read on. These come with the program. The orchestral ones were made with the free 32 MB sound library; the 8-bit ones need no library at all:

| Piece | Mood | Audio | Score |
|---|---|---|---|
| Ashen Crown | Heroic main theme, orchestra | [m4a](docs/audio/hero_theme.m4a) | [JSON](maestro/examples/hero_theme.json) |
| Lantern Village | Warm waltz for a village | [m4a](docs/audio/lantern_village.m4a) | [JSON](maestro/examples/lantern_village.json) |
| Iron Tide | Fast battle music | [m4a](docs/audio/iron_tide.m4a) | [JSON](maestro/examples/iron_tide.json) |
| The Drowned Library | Mysterious dungeon | [m4a](docs/audio/drowned_library.m4a) | [JSON](maestro/examples/drowned_library.json) |
| Bamboo Rain | Calm, with guzheng, dizi and erhu | [m4a](docs/audio/bamboo_rain.m4a) | [JSON](maestro/examples/bamboo_rain.json) |
| Pocket Meadow | Cheerful 8-bit tune for a platformer, loops | [m4a](docs/audio/pocket_meadow.m4a) | [JSON](maestro/examples/pocket_meadow.json) |
| Last Continue | 8-bit boss fight, loops | [m4a](docs/audio/last_continue.m4a) | [JSON](maestro/examples/last_continue.json) |

You get the mix, one file per instrument (WAV), MIDI and sheet music (MusicXML). If the flute annoys you, take out the flute. If one bar is wrong, change one bar. That is the difference from services that generate a finished recording.

## How it goes

1. Tell an assistant such as Claude what you need: "a calm theme for the village in my pixel-art game, about a minute, with flute and guitar". It writes the score and checks it with Maestro.
2. Open the score. You see which instrument plays where, and any mistakes in it.
3. Change the mood of a section or the tempo, press **Render**, and listen. **M** and **S** mute an instrument or play it alone.
4. Take the files into your game, or the MIDI into another music program.

For real instruments, open **Sounds** once and install GeneralUser GS (32 MB). Without it you hear a simple built-in synthesiser. The 8-bit sounds are always built in.

## What to expect

- The quality of the composition depends on the language model and on your instructions. Maestro checks bars and ranges, not taste.
- No singing with words and no recorded audio tracks.
- **Seamless loop** makes the whole piece repeat without a gap. An intro that plays only once has to be a piece of its own.
- The sound is good but it is not a Hollywood library. You can use any other SoundFont (`.sf2`) or folder of single WAV notes, or load `performance.mid` into a DAW with better instruments.
- SoundFont modulators and filter envelopes are not implemented, so some presets sound simpler than in FluidSynth.

Want a singer or a finished recording at once? An audio generator does that better. Can you use a DAW? Then you have more control there. Maestro is for people in between.

## Install

### Mac and Windows app

Download it from [Releases](https://github.com/will21133/maestro/releases/latest). Python is not needed.

| System | File |
|---|---|
| Mac with Apple silicon (M1 or later), macOS 14 or later | `Maestro-…-macOS-arm64.dmg` |
| Mac with an Intel processor, macOS 14 or later | `Maestro-…-macOS-x86_64.dmg` |
| Windows 10 or 11, 64-bit | `Maestro-…-Windows-x64-setup.exe`, or the `.zip` without installation |

The programs are not signed with a paid developer certificate, so the system warns you the first time:

- **Mac:** drag Maestro to Applications and open it once. Then go to System Settings, Privacy & Security, and choose **Open Anyway**.
- **Windows:** choose **More info**, then **Run anyway**.

Maestro opens as a page in your browser. The page is served by the program on your own computer and is not reachable from other computers.

### Python package

For Linux, or if you already use Python 3.9 or later. The only dependency is numpy.

```bash
pip install git+https://github.com/will21133/maestro
maestro app
```

## With an AI assistant

Maestro has an MCP server, so the assistant can write, check and render by itself. [How to connect it](docs/ai-assistants.md). Without MCP, give any language model [the guide](maestro/AI_GUIDE.md), let it write the JSON, and paste that into the app.

## FAQ

**Can I use the music in a commercial game?** Maestro claims no rights to your music. Look at two other licences: that of the sample library you use (table below) and the terms of the AI service that wrote the score.

**Does it need an internet connection?** Only to download a sample library, and for your AI assistant. Maestro itself sends nothing. If you ask it to check for a new version, it asks GitHub for the version number.

**Do I need to know music theory?** No. You describe the scene and the assistant writes the score. If you do know it, you can write or correct the score yourself.

**How long does a render take?** The five examples, about one minute each, need roughly 5 to 15 seconds of processor time per take on an Apple silicon Mac.

**Where are my files?** In `Music/Maestro` in your home folder, one folder per render. Change it with the environment variable `MAESTRO_OUTPUT`. Sample libraries are stored in your user data folder, or where `MAESTRO_SAMPLES` points.

**How do I close the app?** Press **Quit** in the page. The Mac and Windows app also stops by itself about 15 minutes after the page was closed. If you started `maestro app` in a terminal, press Ctrl+C there.

<details>
<summary><b>What a score looks like, and how it is performed</b></summary>

```json
{
  "title": "Ashen Crown", "tempo": 92, "key": "D minor",
  "form": ["intro", "A", "B", "outro"],
  "sections": {
    "intro": { "emotion": "mysterious", "dynamic": "pp" },
    "B": { "emotion": "epic", "dynamic": "f" }
  },
  "tracks": [
    { "name": "Horn", "instrument": "french_horn",
      "parts": { "A": "D4/q. A4/e A4/h | Bb4/q A4/q G4/q F4/q" } }
  ]
}
```

The [composition guide](maestro/AI_GUIDE.md) explains the whole format on one page. It is the same text that the AI assistant reads.

- The whole ensemble shares one flexible tempo: it moves inside phrases, relaxes at their ends, slows down before the end and holds fermatas.
- Every player has a habit of rushing or dragging. Strings and brass speak a little later than a piano.
- Loudness follows written dynamics, strong beats, the arc of the phrase and the contour of the melody.
- Piano and harp chords roll slightly from the bottom and the top note stands out.
- Vibrato, small tuning errors, grace notes, ghost notes on the snare.
- 13 emotion presets (heroic, epic, battle, sad, romantic, calm, mysterious, tense, dark, joyful, playful, nostalgic, neutral) for each section, with fine tuning.
- The random details come from a seed. The same seed and sounds give the same performance. Another seed gives another take.

</details>

<details>
<summary><b>Sound libraries and their licences</b></summary>

The libraries are not part of Maestro. You install them with one click or `maestro fetch <name>`.

| Name | Library | Size | Licence |
|---|---|---|---|
| `generaluser` | [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS) by S. Christian Collins | 32 MB | Own licence: free for private and commercial music |
| `musescore` | [MuseScore General](https://musescore.org/en/handbook/3/soundfonts-and-sfz-files) | 216 MB | MIT |
| `salamander` | [Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html) by Alexander Holm | 310 MB | CC BY 3.0 (give credit) |
| `vsco2` | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) | about 1 GB | CC0 |
| `sso` | [Sonatina Symphonic Orchestra](https://github.com/peastman/sso) | about 500 MB | CC Sampling Plus 1.0 |

</details>

<details>
<summary><b>Command line and development</b></summary>

```bash
maestro fetch generaluser                         # real instruments, 32 MB, once
maestro check my_theme.json                       # beats per bar, ranges, structure
maestro render my_theme.json -o theme --takes 3   # three different performances
```

```bash
git clone https://github.com/will21133/maestro && cd maestro
python -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m unittest                      # tests
PYTHON=.venv/bin/python bash scripts/make-dmg.sh  # Mac app (needs: pip install pyinstaller)
```

| File | Role |
|---|---|
| `notation.py`, `theory.py` | Reads and checks the score |
| `emotion.py`, `perform.py` | The human performance |
| `sf2.py`, `wavlib.py`, `synth.py` | SoundFont player, WAV samples, built-in synth |
| `render.py`, `export.py` | Mix, reverb, mastering; MIDI and MusicXML |
| `mcp_server.py` | MCP server, standard library only |
| `app/` | The local app: a small HTTP server and one page without a framework |

Bug reports and example scores are welcome in [Issues](https://github.com/will21133/maestro/issues).

</details>

## How it was made

I am a student and wrote this with a lot of help from AI coding tools; the commit history shows it. The example scores were written by an AI as well: that is what the program is for.

## Licence

[MIT](LICENSE). To cite Maestro, use [CITATION.cff](CITATION.cff).
