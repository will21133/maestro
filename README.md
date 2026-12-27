<p align="center">
  <img src="maestro/app/static/icon.svg" width="88" height="88" alt="Maestro icon">
</p>

<h1 align="center">Maestro</h1>

<p align="center">
  <b>Game music written by your AI assistant, performed like people play it.</b><br>
  Free and open source. Mac and Windows app, command line, Python package and MCP server.
</p>

<p align="center">
  <a href="https://github.com/will21133/maestro/releases/latest">Download</a> ·
  <a href="#listen">Listen</a> ·
  <a href="#use-it-with-claude-cursor-and-other-ai-assistants-mcp">AI / MCP</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="docs/README.zh-CN.md">中文说明</a>
</p>

<p align="center">
  <a href="https://github.com/will21133/maestro/actions/workflows/build.yml"><img src="https://github.com/will21133/maestro/actions/workflows/build.yml/badge.svg" alt="Build"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-blue" alt="Python 3.9 or later">
  <img src="https://img.shields.io/badge/MCP-server-6f42c1" alt="MCP server">
</p>

![The Maestro app with an orchestral theme: instruments by section, emotion of every section, and the finished render](docs/images/app.jpg)

## What is Maestro?

Maestro turns a **text score into finished game music**. A large language model such as Claude writes the score as JSON. Maestro then performs it with a virtual ensemble, plays it with samples of real instruments, mixes it and writes the files a game needs:

- the **mix** and one **stem per instrument** as WAV
- the performance and the plain score as **MIDI**
- **sheet music** as MusicXML, for MuseScore, Sibelius or Dorico

The language model does what it is good at, which is notes, harmony, form and instrumentation. Maestro does what a language model cannot do: timing, touch and sound. Everything runs on your own computer and the result stays editable, down to a single note.

**Who it is for:** solo developers and small teams who need original music for a game, students and game jam teams, and composers who want a quick sketch with stems and MIDI to continue in their own DAW.

## Listen

All five pieces ship with Maestro as example scores. They were rendered with the free GeneralUser GS library (32 MB) and nothing else.

| Piece | Mood | Audio | Score |
|---|---|---|---|
| Ashen Crown | Heroic main theme, orchestra | [m4a](docs/audio/hero_theme.m4a) | [JSON](maestro/examples/hero_theme.json) |
| Lantern Village | Warm waltz for a village | [m4a](docs/audio/lantern_village.m4a) | [JSON](maestro/examples/lantern_village.json) |
| Iron Tide | Fast battle music | [m4a](docs/audio/iron_tide.m4a) | [JSON](maestro/examples/iron_tide.json) |
| The Drowned Library | Mysterious dungeon | [m4a](docs/audio/drowned_library.m4a) | [JSON](maestro/examples/drowned_library.json) |
| Bamboo Rain | Calm, with guzheng, dizi and erhu | [m4a](docs/audio/bamboo_rain.m4a) | [JSON](maestro/examples/bamboo_rain.json) |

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

## Quick start

1. Open Maestro and choose an example, or open a score that your AI assistant wrote.
2. Look at the overview: which instrument plays in which section. Problems in the score are listed below it.
3. Change the emotion of a section, the tempo or the seed, and press **Render**.
4. Listen. Mute or solo single instruments with **M** and **S**.
5. Download the WAV, MIDI or MusicXML files, or open the folder with everything.

Without any download you hear the built-in synth. For real instruments, open **Sounds** and install GeneralUser GS (32 MB).

The same on the command line:

```bash
maestro fetch generaluser                         # real instruments, 32 MB, once
maestro check my_theme.json                       # beats per bar, ranges, structure
maestro render my_theme.json -o theme --takes 3   # three different performances
```

## Use it with Claude, Cursor and other AI assistants (MCP)

Maestro includes a [Model Context Protocol](https://modelcontextprotocol.io) server. The assistant reads the composition guide, writes a score, checks it, corrects its mistakes and renders it. Then you ask for changes in plain words: "make the B section sadder", "only strings in the intro".

The app shows the settings for your installation under **Connect AI**, ready to copy. `maestro connect` prints the same.

**Claude Code** (Python package)

```bash
claude mcp add --scope user maestro -- maestro mcp
```

**Claude Code** (Mac app)

```bash
claude mcp add --scope user maestro -- /Applications/Maestro.app/Contents/MacOS/Maestro mcp
```

**Claude Desktop, Cursor and others**

```json
{
  "mcpServers": {
    "maestro": {
      "command": "/Applications/Maestro.app/Contents/MacOS/Maestro",
      "args": ["mcp"]
    }
  }
}
```

On Windows the command is `C:\\Users\\<you>\\AppData\\Local\\Programs\\Maestro\\maestro-cli.exe`.

Then ask, for example: *"Write a calm theme for the village in my pixel-art game, about one minute, with flute and guitar. Check the score and render it with Maestro."*

| Tool | What it does |
|---|---|
| `get_guide` | The composition guide: format, notation, instruments, emotions, arranging advice |
| `get_example_score` | A complete example score |
| `check_score` | Beats per bar, ranges, structure, duration, overview |
| `render_score` | Performance and mix. Returns the paths of all files |
| `list_renders` | Earlier renders and their files |
| `list_instruments`, `list_emotions` | What a score can use |
| `list_sample_sources`, `download_samples` | Free sample libraries. The assistant has to ask you before a download |

## What a score looks like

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

## What makes it sound human

- The whole ensemble shares one flexible tempo: it moves inside phrases, relaxes at their ends, slows down before the end and holds fermatas.
- Every player has a habit of rushing or dragging. Strings and brass speak a little later than a piano.
- Loudness follows written dynamics, strong beats, the arc of the phrase and the contour of the melody.
- Piano and harp chords roll slightly from the bottom and the top note stands out.
- Vibrato, small tuning errors, grace notes, ghost notes on the snare.
- 13 emotion presets (heroic, epic, battle, sad, romantic, calm, mysterious, tense, dark, joyful, playful, nostalgic, neutral) for each section, with fine tuning.
- The random details come from a seed. The same seed and sounds give the same performance. Another seed gives another take.

## How it compares

| | Maestro | AI audio generators | DAW with sample libraries | MIDI from a chatbot |
|---|---|---|---|---|
| You get | Mix, stems, MIDI, sheet music | Finished audio | Anything you can make | Notes on a rigid grid |
| Change one note or instrument | Yes, in the score | Usually by generating again | Yes | Yes, in another program |
| Realism | Good for sampled instruments, limited by the library | Often very high, including vocals | Highest, with skill and time | Depends on the player |
| Vocals with lyrics | No | Many can | Yes | No |
| Skill needed | Describe what you want | Describe what you want | Months of practice | Some |
| Runs offline | Yes, apart from the AI assistant that writes the score | Mostly not | Yes | Partly |
| Price | Free, open source | Often a subscription | Free to expensive | Free |

In short: choose an audio generator if you want a finished recording with a singer. Choose a DAW if you can use one and want full control. Choose Maestro if you want music that you can edit, take apart into stems and rebuild, without a studio.

## Limits

- The quality of the composition depends on the language model and on your instructions. Maestro checks bars and ranges, not taste.
- No singing with words and no recorded audio tracks.
- No automatic seamless loops yet: reverb and the final ritardando fade out at the end.
- The sound is good but it is not a Hollywood library. You can use any other SoundFont (`.sf2`) or folder of single WAV notes, or load `performance.mid` into a DAW with better instruments.
- SoundFont modulators and filter envelopes are not implemented, so some presets sound simpler than in FluidSynth.

## FAQ

**Is Maestro free?** Yes. The code is under the MIT licence, and there is no account, no subscription and no tracking.

**Can I use the music in a commercial game?** Maestro claims no rights to your music. Look at two other licences: that of the sample library you use (table below) and the terms of the AI service that wrote the score.

**Does it need an internet connection?** Only to download a sample library, and for your AI assistant. Maestro itself sends nothing.

**Do I need to know music theory?** No. You describe the scene and the assistant writes the score. If you do know it, you can write or correct the score yourself.

**Which AI models work?** Any client that supports local MCP servers. Without MCP, give the model [the guide](maestro/AI_GUIDE.md), let it write the JSON and paste that into the app.

**How long does a render take?** The five examples, about one minute each, need roughly 5 to 15 seconds of processor time per take on an Apple silicon Mac.

**Where are my files?** In `Music/Maestro` in your home folder, one folder per render. Change it with the environment variable `MAESTRO_OUTPUT`. Sample libraries are stored in your user data folder, or where `MAESTRO_SAMPLES` points.

**How do I close the app?** Press **Quit** in the page. The Mac and Windows app also stops by itself about 15 minutes after the page was closed. If you started `maestro app` in a terminal, press Ctrl+C there.

**Can I get Chinese messages?** Yes. The language follows your system. `MAESTRO_LANG=zh` or `MAESTRO_LANG=en` sets it, and the app has a switch.

## Sample libraries and their licences

The libraries are not part of Maestro. You install them with one click or `maestro fetch <name>`.

| Name | Library | Size | Licence |
|---|---|---|---|
| `generaluser` | [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS) by S. Christian Collins | 32 MB | Own licence: free for private and commercial music |
| `musescore` | [MuseScore General](https://musescore.org/en/handbook/3/soundfonts-and-sfz-files) | 216 MB | MIT |
| `salamander` | [Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html) by Alexander Holm | 310 MB | CC BY 3.0 (give credit) |
| `vsco2` | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) | about 1 GB | CC0 |
| `sso` | [Sonatina Symphonic Orchestra](https://github.com/peastman/sso) | about 500 MB | CC Sampling Plus 1.0 |

## For developers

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

## How it was made

I am a student and wrote this with a lot of help from AI coding tools; the commit history shows it. The example scores were written by an AI as well: that is what the program is for.

## Licence

[MIT](LICENSE). To cite Maestro, use [CITATION.cff](CITATION.cff).
