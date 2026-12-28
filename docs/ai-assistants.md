# Using Maestro with an AI assistant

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
