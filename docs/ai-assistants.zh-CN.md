# 让 AI 助手使用 Maestro

Maestro 自带 [MCP](https://modelcontextprotocol.io) 服务器。助手会先读写谱指南，然后写谱、检查、改错、渲染。之后直接用大白话提要求就行：“B 段再悲伤一点”“前奏只留弦乐”。

应用的**连接 AI** 页面里有针对你这次安装的现成配置，复制即可；`maestro connect` 会打印同样的内容。

**Claude Code**（Python 包）

```bash
claude mcp add --scope user maestro -- maestro mcp
```

**Claude Code**（Mac 应用）

```bash
claude mcp add --scope user maestro -- /Applications/Maestro.app/Contents/MacOS/Maestro mcp
```

**Claude Desktop、Cursor 等**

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

Windows 上的命令是 `C:\\Users\\<用户名>\\AppData\\Local\\Programs\\Maestro\\maestro-cli.exe`。

然后可以这样说：*“给我的像素风游戏里的村庄写一首平静的主题曲，一分钟左右，用长笛和吉他。用 Maestro 检查乐谱并渲染。”*

| 工具 | 作用 |
|---|---|
| `get_guide` | 写谱指南：格式、音符写法、乐器、情感、编曲建议 |
| `get_example_score` | 一首完整的示例乐谱 |
| `check_score` | 检查小节拍数、音域、结构，返回时长和一览 |
| `render_score` | 演奏 + 混音，返回全部文件路径 |
| `list_renders` | 以前的渲染和文件 |
| `list_instruments`、`list_emotions` | 乐谱里能用的乐器和情感 |
| `list_sample_sources`、`download_samples` | 免费采样库，下载前助手必须先问你 |
