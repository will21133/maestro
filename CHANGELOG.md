# Changelog

## 0.4.0 (2026-12-30)

### Added
- **8-bit sounds** for pixel games: `chip_square`, `chip_pulse`, `chip_thin`, `chip_triangle` and `chip_drums`. They are built in, play exactly in time and need no sample library.
- Two example scores that loop: Pocket Meadow and Last Continue.

## 0.3.0 (2026-12-29)

### Added
- **Seamless loops** for background music (`loop` in the app, the command line, MCP and the score): the end leads back to the start, the last notes ring over the first bar, no final ritardando, and loop points in the WAV files.
- The app can check for a new version, when asked or once a day if switched on.

## 0.2.0 (2026-12-25)

### Added
- **App.** `maestro app` opens a local page, in English and Chinese: examples, your own scores, overview of sections and instruments, emotion per section, tempo, seed, takes, rendering with progress and cancel, playback with mute and solo per instrument, downloads, earlier renders, sample libraries and ready settings for AI assistants.
- **Installers.** Disk images for Macs with Apple silicon and Intel processors, an installer and a portable zip for Windows. Python is not needed.
- Four example scores: Lantern Village, Iron Tide, The Drowned Library, Bamboo Rain.
- MCP: `list_renders`, progress messages, cancellation, a choice of example scores, protocol version 2025-11-25.
- Command line: `app`, `connect`, `examples`, `renders`, `selftest`, `quit`, `--version`. Example names work in place of files.
- Loudness in LUFS for every render. Mixes are levelled to -16 LUFS; pieces with high peaks may come out quieter.
- MIDI files with section markers, section tempos and key signature. MusicXML with playback instruments.
- Tests, and a workflow that tests on Linux, macOS and Windows and builds the releases.

### Changed
- English is the main language. Chinese messages, guide and tool descriptions follow the system language or `MAESTRO_LANG=zh`.
- Wrong scores get a specific error that names the track, the section and the problem.
- A render is written completely or not at all. It never overwrites files that Maestro did not write.
- `download_samples` needs `user_agreed: true`.
- Installed with pip, sample libraries go to the user's data folder instead of the Python folder. From a git clone they stay in `samples/`.
- `render_score` returns the path of every stem instead of the folder (`stems_dir`).

### Fixed
- The same seed did not always give the same audio: vibrato used unseeded random numbers, and built-in sounds depended on earlier renders.
- An unknown library name stopped the MCP server.
- Two tracks with the same name overwrote each other.
- With a piano-only library installed, every other instrument fell back to the synth.
- More than 24 tracks could put a melodic track on the MIDI drum channel.
- MIDI notes were cut when the same pitch was repeated while the old note was still sounding.
- MusicXML bars could be too short with unusual note values.
- Stems did not follow the level changes of the mix.

## 0.1.0

First version: notation, humanised performance, SoundFont player, mix, MIDI and MusicXML export, command line and MCP server.
